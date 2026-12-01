# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math
from datetime import UTC, datetime

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval


def _to_naive_utc(dt):
    if not dt:
        return False
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


class HelpdeskSLA(models.Model):
    _name = "helpdesk.sla"
    _description = "Helpdesk SLA Policies"
    _order = "name"

    def _default_sla_team_id(self):
        team_id = self.env.context.get("default_team_id")
        if team_id:
            return team_id
        return self.env["helpdesk.team"].search([("use_sla", "=", True)], limit=1)

    name = fields.Char(string="Name", required=True, translate=True)
    description = fields.Html(string="SLA Policy Description", translate=True)
    active = fields.Boolean(string="Active", default=True)
    team_id = fields.Many2one(
        "helpdesk.team",
        string="Helpdesk Team",
        required=True,
        default=_default_sla_team_id,
    )
    criteria_domain = fields.Char(
        string="Tickets Criteria",
        default="[]",
        help="Optional filter restricting which tickets in this team qualify for this policy.",
    )
    stage_id = fields.Many2one(
        "helpdesk.stage",
        string="Reach Stage",
        compute="_compute_stage_id",
        store=True,
        readonly=False,
        domain="[('team_ids', '=', team_id)]",
        help="Tickets must reach this stage (or a later stage) within the target working hours.",
    )
    exclude_stage_ids = fields.Many2many(
        "helpdesk.stage",
        string="Excluding Stages",
        domain="[('team_ids', '=', team_id), ('id', '!=', stage_id)]",
        help="Working hours spent in these stages pause the SLA countdown and shift the deadline.",
    )
    company_id = fields.Many2one(
        "res.company",
        related="team_id.company_id",
        string="Company",
        store=True,
        readonly=True,
    )
    time = fields.Float(
        string="Within",
        default=0.0,
        required=True,
        help="Target working hours allowed to reach the destination stage.",
    )
    ticket_count = fields.Integer(
        string="Ticket Count",
        compute="_calc_sla_ticket_count",
    )

    @api.depends("team_id")
    def _compute_stage_id(self):
        for sla in self:
            if sla.team_id and (not sla.stage_id or sla.team_id not in sla.stage_id.team_ids):
                sla.stage_id = sla.team_id._get_closing_stage()

    def _calc_sla_ticket_count(self):
        grouped = self.env["helpdesk.sla.status"]._read_group(
            [
                ("sla_id", "in", self.ids),
                ("ticket_id.active", "=", True),
                ("ticket_id.stage_id.fold", "=", False),
            ],
            ["sla_id"],
            ["__count"],
        )
        counts = {sla.id: count for sla, count in grouped}
        for sla in self:
            sla.ticket_count = counts.get(sla.id, 0)

    def _parse_criteria_domain(self):
        self.ensure_one()
        raw = (self.criteria_domain or "").strip()
        if not raw:
            return Domain.TRUE
        try:
            parsed = safe_eval(raw)
        except Exception:
            return Domain.TRUE
        return Domain(parsed) if parsed else Domain.TRUE

    def search_tickets_domain(self):
        self.ensure_one()
        dom = Domain([("team_id", "=", self.team_id.id), ("active", "=", True)])
        if self.stage_id:
            dom &= Domain([("stage_id.sequence", "<=", self.stage_id.sequence)])
        dom &= self._parse_criteria_domain()
        return dom

    def search_tickets(self):
        self.ensure_one()
        return self.env["helpdesk.ticket"].sudo().search(self.search_tickets_domain())

    def _sync_matching_tickets(self):
        Ticket = self.env["helpdesk.ticket"].sudo()
        for sla in self:
            candidates = Ticket.search([("team_id", "=", sla.team_id.id), ("active", "=", True)])
            existing_status_tickets = (
                self.env["helpdesk.sla.status"]
                .sudo()
                .search([("sla_id", "=", sla.id)])
                .mapped("ticket_id")
            )
            (candidates | existing_status_tickets)._sla_apply(keep_reached=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_matching_tickets()
        return records

    def write(self, vals):
        prev_teams = self.mapped("team_id")
        res = super().write(vals)
        sync_keys = {
            "team_id",
            "criteria_domain",
            "stage_id",
            "exclude_stage_ids",
            "time",
            "active",
        }
        if sync_keys.intersection(vals):
            self._sync_matching_tickets()
            removed_teams = prev_teams - self.mapped("team_id")
            if removed_teams:
                self.env["helpdesk.ticket"].sudo().search(
                    [("team_id", "in", removed_teams.ids)]
                )._sla_apply(keep_reached=True)
        return res

    def action_open_helpdesk_ticket(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_tree"
        )
        action["domain"] = [
            ("sla_ids", "in", [self.id]),
            ("stage_id.fold", "=", False),
        ]
        action["context"] = {"default_team_id": self.team_id.id}
        return action


class HelpdeskSLAStatus(models.Model):
    _name = "helpdesk.sla.status"
    _description = "Ticket SLA Status"
    _table = "helpdesk_sla_status"
    _order = "deadline asc, sla_stage_id"
    _rec_name = "sla_id"

    ticket_id = fields.Many2one(
        "helpdesk.ticket",
        string="Ticket",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sla_id = fields.Many2one(
        "helpdesk.sla",
        string="SLA",
        required=True,
        ondelete="cascade",
    )
    sla_stage_id = fields.Many2one(
        "helpdesk.stage",
        related="sla_id.stage_id",
        string="SLA Stage",
        store=True,
    )
    deadline = fields.Datetime(
        string="Deadline",
        compute="_compute_deadline",
        compute_sudo=True,
        store=True,
    )
    reached_datetime = fields.Datetime(
        string="Reached Date",
        help="Timestamp when the ticket first reached the SLA target stage.",
    )
    status = fields.Selection(
        [
            ("failed", "Failed"),
            ("reached", "Reached"),
            ("ongoing", "Ongoing"),
        ],
        string="Status",
        compute="_compute_status",
        compute_sudo=True,
        search="_find_sla_status",
    )
    color = fields.Integer(
        string="Color Index",
        compute="_compute_color",
    )
    exceeded_hours = fields.Float(
        string="Exceeded Working Hours",
        compute="_calc_exceeded_hours",
        compute_sudo=True,
        store=True,
        help=(
            "Positive values indicate working hours past deadline; "
            "negative values indicate hours remaining."
        ),
    )

    def _compute_excluded_working_hours(self, ticket, sla):
        if not sla.exclude_stage_ids:
            return 0.0
        tracking = ticket.duration_tracking or {}
        excluded_minutes = 0.0
        for stage in sla.exclude_stage_ids:
            excluded_minutes += float(tracking.get(str(stage.id), 0) or 0)
        return excluded_minutes / 60.0

    @api.depends(
        "ticket_id.create_date",
        "ticket_id.stage_id",
        "ticket_id.duration_tracking",
        "ticket_id.team_id.resource_calendar_id",
        "sla_id.time",
        "sla_id.exclude_stage_ids",
    )
    def _compute_deadline(self):
        now = fields.Datetime.now()
        for status in self:
            ticket = status.ticket_id
            sla = status.sla_id
            if not ticket or not sla:
                status.deadline = False
                continue
            # Never recalculate once reached or already failed (unless currently paused)
            if status.reached_datetime:
                continue
            if (
                status.deadline
                and status.deadline < now
                and ticket.stage_id not in sla.exclude_stage_ids
            ):
                continue
            if ticket.stage_id in sla.exclude_stage_ids:
                status.deadline = False
                continue

            calendar = ticket.team_id.resource_calendar_id or ticket.company_id.resource_calendar_id
            start_dt = ticket.create_date or now
            if not calendar:
                status.deadline = start_dt
                continue

            avg_hour = calendar.hours_per_day or 8.0
            total_hours = max(float(sla.time or 0.0), 0.0)
            whole_days = int(math.floor(total_hours / avg_hour)) if avg_hour > 0 else 0
            rem_hours = total_hours - (whole_days * avg_hour)
            excluded_hours = self._compute_excluded_working_hours(ticket, sla)

            anchor = calendar.plan_hours(0, start_dt, compute_leaves=True) or start_dt
            anchor = _to_naive_utc(anchor)
            if whole_days > 0:
                planned_day = calendar.plan_days(whole_days + 1, anchor, compute_leaves=True)
                if planned_day:
                    planned_day = _to_naive_utc(planned_day)
                    # Preserve time-of-day on the target working day, snapped into working hours
                    candidate = datetime(
                        planned_day.year,
                        planned_day.month,
                        planned_day.day,
                        anchor.hour,
                        anchor.minute,
                        anchor.second,
                    )
                    snapped = calendar.plan_hours(0, candidate, compute_leaves=True)
                    base_dt = _to_naive_utc(snapped) if snapped else planned_day
                else:
                    base_dt = calendar.plan_hours(
                        whole_days * avg_hour, anchor, compute_leaves=True
                    )
                    base_dt = _to_naive_utc(base_dt) if base_dt else anchor
            else:
                base_dt = anchor

            extra_hours = rem_hours + excluded_hours
            final_dt = calendar.plan_hours(extra_hours, base_dt, compute_leaves=True) or base_dt
            status.deadline = _to_naive_utc(final_dt)

    @api.depends("deadline", "reached_datetime")
    def _compute_status(self):
        now = fields.Datetime.now()
        for status in self:
            if status.reached_datetime and status.deadline:
                status.status = "reached" if status.reached_datetime < status.deadline else "failed"
            elif status.reached_datetime:
                status.status = "reached"
            elif not status.deadline or status.deadline > now:
                status.status = "ongoing"
            else:
                status.status = "failed"

    @api.model
    def _find_sla_status(self, operator, value):
        if operator not in ("=", "!=", "in", "not in"):
            return Domain.TRUE
        values = value if isinstance(value, (list, tuple, set)) else [value]
        now = fields.Datetime.now()
        parts = []
        for val in values:
            if val == "reached":
                parts.append(
                    Domain(
                        [
                            ("reached_datetime", "!=", False),
                            "|",
                            ("deadline", "=", False),
                            ("reached_datetime", "<", fields.Datetime.to_string(now)),
                        ]
                    )
                )
            elif val == "ongoing":
                parts.append(
                    Domain(
                        [
                            ("reached_datetime", "=", False),
                            "|",
                            ("deadline", "=", False),
                            ("deadline", ">", now),
                        ]
                    )
                )
            elif val == "failed":
                parts.append(
                    Domain(
                        [
                            ("deadline", "!=", False),
                            ("reached_datetime", "=", False),
                            ("deadline", "<=", now),
                        ]
                    )
                )
        combined = Domain.OR(parts) if parts else Domain.FALSE
        if operator in ("!=", "not in"):
            return ~combined
        return combined

    @api.depends("status")
    def _compute_color(self):
        palette = {"failed": 1, "reached": 10, "ongoing": 0}
        for status in self:
            status.color = palette.get(status.status, 0)

    @api.depends("deadline", "reached_datetime", "ticket_id.team_id.resource_calendar_id")
    def _calc_exceeded_hours(self):
        now = fields.Datetime.now()
        for status in self:
            if not status.deadline:
                status.exceeded_hours = 0.0
                continue
            ref_dt = status.reached_datetime or now
            calendar = (
                status.ticket_id.team_id.resource_calendar_id
                or status.ticket_id.company_id.resource_calendar_id
            )
            if not calendar:
                status.exceeded_hours = (ref_dt - status.deadline).total_seconds() / 3600.0
                continue
            if ref_dt >= status.deadline:
                status.exceeded_hours = calendar.get_work_hours_count(
                    status.deadline, ref_dt, compute_leaves=True
                )
            else:
                status.exceeded_hours = -calendar.get_work_hours_count(
                    ref_dt, status.deadline, compute_leaves=True
                )
