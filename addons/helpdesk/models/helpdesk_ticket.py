# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import heapq
import re
from datetime import timedelta

from lxml import etree, html
from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import SQL, email_normalize, format_duration


def _strip_quotes_and_signature(raw_html):
    """Extract clean ticket description HTML stripping quoted replies and '--' signatures."""
    if not raw_html:
        return ""
    try:
        doc = html.fragment_fromstring(str(raw_html), create_parent="div")
        for node in doc.xpath(
            ".//*[@data-o-mail-quote='1'] | .//blockquote | .//*[contains(@class, 'gmail_quote')]"
        ):
            parent = node.getparent()
            if parent is not None:
                parent.remove(node)
        cleaned = "".join(
            etree.tostring(child, encoding="unicode")
            if isinstance(child, etree._Element)
            else str(child)
            for child in ([doc.text] if doc.text else [])
            + [item for child in doc for item in (child, child.tail) if item is not None]
        )
    except Exception:
        cleaned = str(raw_html)
    # Strip trailing plain-text/HTML '-- ' email signature block
    parts = re.split(r"(?:<br\s*/?>|\n|<p[^>]*>)\s*--\s*(?:<br\s*/?>|\n|</p>)", cleaned, maxsplit=1)
    return parts[0].strip()


class HelpdeskTicket(models.Model):
    _name = "helpdesk.ticket"
    _description = "Helpdesk Ticket"
    _inherit = [
        "mail.activity.mixin",
        "mail.tracking.duration.mixin",
        "portal.mixin",
        "rating.mixin",
        "utm.mixin",
    ]
    _order = "priority desc, id desc"
    _track_duration_field = "stage_id"
    _priority_field = "priority"
    _primary_email = "partner_email"
    _mail_defaults_to_email = True
    _mail_thread_customer = True

    def _default_team_id(self):
        team_id = self.env.context.get("default_team_id")
        if team_id:
            return team_id
        Team = self.env["helpdesk.team"]
        member_team = Team.search([("member_ids", "in", [self.env.uid])], limit=1)
        return member_team or Team.search([], limit=1)

    name = fields.Char(string="Subject", required=True, index=True, tracking=True)
    ticket_ref = fields.Char(
        string="Ticket IDs Sequence",
        readonly=True,
        copy=False,
        index=True,
    )
    team_id = fields.Many2one(
        "helpdesk.team",
        string="Helpdesk Team",
        default=_default_team_id,
        index=True,
        tracking=True,
    )
    use_sla = fields.Boolean(related="team_id.use_sla", string="Use SLA")
    team_privacy_visibility = fields.Selection(
        related="team_id.privacy_visibility",
        string="Team Visibility",
    )
    company_id = fields.Many2one(
        "res.company",
        related="team_id.company_id",
        string="Company",
        store=True,
        readonly=True,
    )
    description = fields.Html(
        string="Description",
        sanitize_attributes=False,
    )
    active = fields.Boolean(string="Active", default=True)
    tag_ids = fields.Many2many("helpdesk.tag", string="Tags")
    color = fields.Integer(string="Color Index", default=0)

    kanban_state = fields.Selection(
        [
            ("normal", "In Progress"),
            ("done", "Ready"),
            ("blocked", "Blocked"),
        ],
        string="Kanban State",
        default="normal",
        required=True,
        copy=False,
    )
    kanban_state_label = fields.Char(
        string="Kanban State Label",
        compute="_compute_kanban_state_label",
        tracking=True,
    )
    legend_blocked = fields.Char(
        related="stage_id.legend_blocked", string="Kanban Blocked Explanation"
    )
    legend_done = fields.Char(related="stage_id.legend_done", string="Kanban Valid Explanation")
    legend_normal = fields.Char(
        related="stage_id.legend_normal", string="Kanban Ongoing Explanation"
    )

    domain_user_ids = fields.Many2many(
        "res.users",
        compute="_calc_domain_user_ids",
        string="Assignable Users",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Assigned to",
        compute="_calc_user_and_stage_ids",
        store=True,
        readonly=False,
        tracking=True,
        domain="[('id', 'in', domain_user_ids)]",
    )
    properties = fields.Properties(
        string="Properties",
        definition="team_id.ticket_properties",
        copy=True,
    )

    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        index=True,
        tracking=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
    )
    commercial_partner_id = fields.Many2one(
        "res.partner",
        related="partner_id.commercial_partner_id",
        string="Commercial Entity",
    )
    partner_name = fields.Char(
        string="Customer Name",
        compute="_compute_partner_info",
        store=True,
        readonly=False,
    )
    partner_email = fields.Char(
        string="Customer Email",
        compute="_compute_partner_info",
        inverse="_inverse_partner_email",
        store=True,
        readonly=False,
    )
    partner_phone = fields.Char(
        string="Phone",
        compute="_compute_partner_info",
        inverse="_inverse_partner_phone",
        store=True,
        readonly=False,
    )
    utm_reference = fields.Char(string="UTM Origin Reference", index="btree_not_null")

    def _get_html_link(self, title=None):
        self.ensure_one()
        from markupsafe import Markup

        label = title or self.display_name
        href = f"/odoo/all-tickets/{self.id}"
        return Markup('<a href="%s" data-oe-model="helpdesk.ticket" data-oe-id="%s">%s</a>') % (
            href,
            self.id,
            label,
        )

    def _get_html_link_with_href(self, title=None):
        self.ensure_one()
        from markupsafe import Markup

        base = self.get_base_url() if hasattr(self, "get_base_url") else ""
        label = title or self.display_name
        href = f"{base}/odoo/all-tickets/{self.id}"
        return Markup('<a href="%s" data-oe-model="helpdesk.ticket" data-oe-id="%s">%s</a>') % (
            href,
            self.id,
            label,
        )
    is_partner_email_update = fields.Boolean(
        string="Partner Email Will Update",
        compute="_compute_is_partner_update",
    )
    is_partner_phone_update = fields.Boolean(
        string="Partner Phone Will Update",
        compute="_compute_is_partner_update",
    )
    partner_ticket_ids = fields.Many2many(
        "helpdesk.ticket",
        compute="_calc_partner_ticket_count",
        string="Partner Tickets",
    )
    partner_ticket_count = fields.Integer(
        string="Customer Tickets",
        compute="_calc_partner_ticket_count",
    )
    partner_open_ticket_count = fields.Integer(
        string="Customer Open Tickets",
        compute="_calc_partner_ticket_count",
    )
    closed_by_partner = fields.Boolean(string="Closed by Partner", readonly=True, copy=False)
    priority = fields.Selection(
        [
            ("0", "Low priority"),
            ("1", "Medium priority"),
            ("2", "High priority"),
            ("3", "Urgent"),
        ],
        string="Priority",
        default="0",
        tracking=True,
    )
    stage_id = fields.Many2one(
        "helpdesk.stage",
        string="Stage",
        compute="_calc_user_and_stage_ids",
        store=True,
        readonly=False,
        ondelete="restrict",
        tracking=1,
        copy=False,
        index=True,
        group_expand="_read_group_stage_ids",
        domain="[('team_ids', '=', team_id)]",
    )
    fold = fields.Boolean(related="stage_id.fold", string="Folded in Kanban")
    date_last_stage_update = fields.Datetime(
        string="Last Stage Update",
        default=fields.Datetime.now,
        readonly=True,
        copy=False,
    )

    # Timing & working-hours fields
    assign_date = fields.Datetime(string="First assignment date", copy=False)
    assign_hours = fields.Float(
        string="Time to first assignment (hours)",
        compute="_calc_assign_hours",
        store=True,
        aggregator="avg",
        copy=False,
    )
    close_date = fields.Datetime(string="Close date", copy=False)
    close_hours = fields.Float(
        string="Working Hours to Close",
        compute="_calc_close_hours",
        store=True,
        aggregator="avg",
        copy=False,
    )
    open_hours = fields.Integer(
        string="Hours Open",
        compute="_calc_open_hours",
        search="_find_open_hours",
        aggregator="avg",
    )
    duration_stage_tracking = fields.Json(
        string="Working Stage Duration",
        compute="_calc_duration_stage_tracking",
    )

    # SLA Fields
    sla_ids = fields.Many2many(
        "helpdesk.sla",
        relation="helpdesk_sla_status",
        column1="ticket_id",
        column2="sla_id",
        string="SLAs",
        copy=False,
    )
    sla_status_ids = fields.One2many(
        "helpdesk.sla.status",
        "ticket_id",
        string="SLA Status",
        copy=False,
    )
    sla_reached = fields.Boolean(
        string="Has SLA reached",
        compute="_compute_sla_rollups",
        compute_sudo=True,
        store=True,
    )
    sla_reached_late = fields.Boolean(
        string="Has SLA reached late",
        compute="_compute_sla_rollups",
        compute_sudo=True,
        store=True,
    )
    sla_deadline = fields.Datetime(
        string="SLA Deadline",
        compute="_compute_sla_rollups",
        compute_sudo=True,
        store=True,
    )
    sla_deadline_hours = fields.Float(
        string="Working Hours until SLA Deadline",
        compute="_compute_sla_rollups",
        compute_sudo=True,
        store=True,
        aggregator="avg",
    )
    sla_fail = fields.Boolean(
        string="Failed SLA Policy",
        compute="_compute_sla_fail_success",
        compute_sudo=True,
        search="_find_sla_fail",
    )
    sla_success = fields.Boolean(
        string="Success SLA Policy",
        compute="_compute_sla_fail_success",
        compute_sudo=True,
        search="_find_sla_success",
    )

    # Response Metrics & Unanswered
    first_response_hours = fields.Float(
        string="Hours to First Response",
        aggregator="avg",
        copy=False,
    )
    avg_response_hours = fields.Float(
        string="Average Hours to Respond",
        aggregator="avg",
        copy=False,
    )
    total_response_hours = fields.Float(
        string="Total Response Hours",
        aggregator="avg",
        copy=False,
    )
    oldest_unanswered_customer_message_date = fields.Datetime(
        string="Oldest Unanswered Customer Message",
        copy=False,
    )
    answered_customer_message_count = fields.Integer(
        string="Answered Customer Messages",
        aggregator="avg",
        copy=False,
    )
    unanswered = fields.Boolean(
        string="Unanswered",
        compute="_calc_unanswered",
        search="_find_unanswered",
        groups="helpdesk.group_helpdesk_user",
    )
    display_extra_info = fields.Boolean(
        string="Display Extra Info",
        compute="_calc_display_extra_info",
    )

    # Bridge Related Flags
    use_credit_notes = fields.Boolean(related="team_id.use_credit_notes")
    use_coupons = fields.Boolean(related="team_id.use_coupons")
    use_giftcards = fields.Boolean(related="team_id.use_giftcards")
    use_product_returns = fields.Boolean(related="team_id.use_product_returns")
    use_product_replacements = fields.Boolean(related="team_id.use_product_replacements")
    use_product_repairs = fields.Boolean(related="team_id.use_product_repairs")

    # ------------------------------------------------------------------
    # Ordering & Display Name
    # ------------------------------------------------------------------

    def _order_field_to_sql(self, table, field_expr, direction, nulls):
        if field_expr == "ticket_ref":
            return super()._order_field_to_sql(table, "id", direction, nulls)
        return super()._order_field_to_sql(table, field_expr, direction, nulls)

    @api.depends("name", "ticket_ref", "partner_name", "partner_id.name")
    @api.depends_context("with_partner")
    def _compute_display_name(self):
        with_partner = self.env.context.get("with_partner")
        for ticket in self:
            ref = ticket.ticket_ref or str(ticket.id or "")
            label = f"{ticket.name or ''} (#{ref})" if ref else (ticket.name or "")
            if with_partner:
                partner_label = ticket.partner_id.name or ticket.partner_name
                if partner_label:
                    label = f"{label} - {partner_label}"
            ticket.display_name = label

    def _compute_access_url(self):
        super()._compute_access_url()
        for ticket in self:
            ticket.access_url = f"/my/ticket/{ticket.id}"

    def _rating_get_parent_field_name(self):
        return "team_id"

    def _calc_display_extra_info(self):
        multi = len(self.env.companies) > 1
        for ticket in self:
            ticket.display_extra_info = multi

    # ------------------------------------------------------------------
    # Core Computed Fields & Constraints
    # ------------------------------------------------------------------

    @api.depends("kanban_state", "legend_blocked", "legend_done", "legend_normal")
    def _compute_kanban_state_label(self):
        for ticket in self:
            labels = {
                "blocked": ticket.legend_blocked,
                "done": ticket.legend_done,
            }
            ticket.kanban_state_label = labels.get(ticket.kanban_state, ticket.legend_normal)

    @api.depends("team_id", "team_id.privacy_visibility", "team_id.message_partner_ids")
    def _calc_domain_user_ids(self):
        helpdesk_group = self.env.ref("helpdesk.group_helpdesk_user", raise_if_not_found=False)
        Users = self.env["res.users"].sudo()
        base_dom = [("share", "=", False)]
        if helpdesk_group:
            base_dom.append(("all_group_ids", "in", [helpdesk_group.id]))
        all_agents = Users.search(base_dom)
        for ticket in self:
            if ticket.team_id and ticket.team_id.privacy_visibility == "invited_internal":
                follower_users = ticket.team_id.message_partner_ids.mapped("user_ids").filtered(
                    lambda u: not u.share
                )
                ticket.domain_user_ids = all_agents | follower_users
            else:
                ticket.domain_user_ids = all_agents

    @api.depends("team_id")
    def _calc_user_and_stage_ids(self):
        for ticket in self:
            team = ticket.team_id
            if not team:
                continue
            if not ticket.stage_id or ticket.stage_id not in team.stage_ids:
                ticket.stage_id = team._determine_stage().get(team.id) or False
            if (
                not ticket.user_id
                and team.auto_assignment
                and team.assign_method in ("randomly", "balanced")
                and not (ticket.stage_id and ticket.stage_id.fold)
            ):
                ticket.user_id = team._determine_user_to_assign().get(team.id) or False

    @api.depends("partner_id")
    def _compute_partner_info(self):
        for ticket in self:
            partner = ticket.partner_id
            if partner:
                ticket.update(
                    {
                        "partner_name": partner.name,
                        "partner_email": partner.email,
                        "partner_phone": partner.phone,
                    }
                )

    def _inverse_partner_email(self):
        if self.env.context.get("helpdesk_partner_sync", True) is False:
            return
        for ticket in self:
            if (
                ticket.partner_id
                and ticket.partner_email
                and ticket.partner_email != ticket.partner_id.email
            ):
                ticket.partner_id.sudo().write({"email": ticket.partner_email})

    def _inverse_partner_phone(self):
        if self.env.context.get("helpdesk_partner_sync", True) is False:
            return
        for ticket in self:
            if (
                ticket.partner_id
                and ticket.partner_phone
                and ticket.partner_phone != ticket.partner_id.phone
            ):
                ticket.partner_id.sudo().write({"phone": ticket.partner_phone})

    @api.depends("partner_id", "partner_email", "partner_phone")
    def _compute_is_partner_update(self):
        for ticket in self:
            ticket.is_partner_email_update = bool(
                ticket.partner_id
                and ticket.partner_email
                and ticket.partner_email != (ticket.partner_id.email or "")
            )
            ticket.is_partner_phone_update = bool(
                ticket.partner_id
                and ticket.partner_phone
                and ticket.partner_phone != (ticket.partner_id.phone or "")
            )

    @api.depends("partner_id", "commercial_partner_id")
    def _calc_partner_ticket_count(self):
        Ticket = self.env["helpdesk.ticket"]
        for ticket in self:
            partner = ticket.commercial_partner_id or ticket.partner_id
            if not partner:
                ticket.partner_ticket_ids = Ticket
                ticket.partner_ticket_count = 0
                ticket.partner_open_ticket_count = 0
                continue
            dom = [("partner_id", "child_of", partner.id)]
            if ticket.id and isinstance(ticket.id, int):
                dom.append(("id", "!=", ticket.id))
            others = Ticket.search(dom)
            ticket.partner_ticket_ids = others
            ticket.partner_ticket_count = len(others)
            ticket.partner_open_ticket_count = len(others.filtered(lambda t: not t.fold))

    @api.constrains("partner_id", "company_id")
    def _check_partner_company(self):
        for ticket in self:
            if (
                ticket.partner_id
                and ticket.partner_id.company_id
                and ticket.company_id
                and ticket.partner_id.company_id != ticket.company_id
            ):
                raise ValidationError(
                    _(
                        "Customer %(partner)s belongs to %(p_company)s and cannot be assigned to a "
                        "ticket under %(t_company)s.",
                        partner=ticket.partner_id.display_name,
                        p_company=ticket.partner_id.company_id.display_name,
                        t_company=ticket.company_id.display_name,
                    )
                )

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        team_id = self.env.context.get("default_team_id")
        if team_id:
            return self.env["helpdesk.stage"].search([("team_ids", "in", [team_id])])
        return stages

    # ------------------------------------------------------------------
    # Working-Hours Duration Tracking, Assign/Close/Open Hours
    # ------------------------------------------------------------------

    @api.depends("stage_id")
    def _compute_duration_tracking(self):
        now = self.env.cr.now()
        for ticket in self:
            duration_dict = dict(ticket.duration_tracking or {})
            last_stage_id = duration_dict.get("s")
            if last_stage_id is not None and duration_dict.get("d"):
                old_update = fields.Datetime.to_datetime(duration_dict["d"])
                calendar = (
                    ticket.team_id.resource_calendar_id or ticket.company_id.resource_calendar_id
                )
                if calendar and old_update < now:
                    minutes = int(
                        round(
                            calendar.get_work_hours_count(old_update, now, compute_leaves=True) * 60
                        )
                    )
                else:
                    minutes = max(0, int((now - old_update) / timedelta(minutes=1)))
                key = str(last_stage_id)
                duration_dict[key] = duration_dict.get(key, 0) + minutes
            duration_dict["s"] = ticket.stage_id.id or 0
            duration_dict["d"] = fields.Datetime.to_string(now)
            ticket.duration_tracking = duration_dict

    @api.depends("duration_tracking", "stage_id", "team_id.resource_calendar_id")
    def _calc_duration_stage_tracking(self):
        now = fields.Datetime.now()
        for ticket in self:
            tracking = dict(ticket.duration_tracking or {})
            result = {}
            for key, val in tracking.items():
                if key not in ("s", "d") and isinstance(val, (int, float)):
                    result[key] = float(val)
            active_stage = tracking.get("s")
            start_raw = tracking.get("d")
            if active_stage and start_raw:
                start_dt = fields.Datetime.to_datetime(start_raw)
                calendar = (
                    ticket.team_id.resource_calendar_id or ticket.company_id.resource_calendar_id
                )
                if calendar and start_dt and start_dt < now:
                    live_min = (
                        calendar.get_work_hours_count(start_dt, now, compute_leaves=True) * 60.0
                    )
                elif start_dt and start_dt < now:
                    live_min = (now - start_dt).total_seconds() / 60.0
                else:
                    live_min = 0.0
                result[str(active_stage)] = result.get(str(active_stage), 0.0) + live_min
            ticket.duration_stage_tracking = result

    @api.depends("create_date", "assign_date", "team_id.resource_calendar_id")
    def _calc_assign_hours(self):
        for ticket in self:
            if not ticket.assign_date or not ticket.create_date:
                ticket.assign_hours = 0.0
                continue
            if ticket.assign_date <= ticket.create_date:
                ticket.assign_hours = 0.0
                continue
            calendar = ticket.team_id.resource_calendar_id or ticket.company_id.resource_calendar_id
            if calendar:
                ticket.assign_hours = calendar.get_work_hours_count(
                    ticket.create_date, ticket.assign_date, compute_leaves=True
                )
            else:
                ticket.assign_hours = (
                    ticket.assign_date - ticket.create_date
                ).total_seconds() / 3600.0

    @api.depends("close_date", "duration_tracking", "stage_id.fold", "team_id.stage_ids")
    def _calc_close_hours(self):
        for ticket in self:
            if not ticket.close_date:
                ticket.close_hours = 0.0
                continue
            tracking = ticket.duration_tracking or {}
            open_stage_ids = {
                str(s.id) for s in ticket.team_id.stage_ids.filtered(lambda st: not st.fold)
            }
            total_minutes = sum(
                float(val or 0.0)
                for key, val in tracking.items()
                if key in open_stage_ids and isinstance(val, (int, float))
            )
            ticket.close_hours = round(total_minutes / 60.0, 2)

    @api.depends("create_date", "close_date")
    def _calc_open_hours(self):
        now = fields.Datetime.now()
        for ticket in self:
            if not ticket.create_date:
                ticket.open_hours = 0
                continue
            end_dt = ticket.close_date or now
            delta_h = max(0.0, (end_dt - ticket.create_date).total_seconds() / 3600.0)
            ticket.open_hours = int(round(delta_h))

    @api.model
    def _find_open_hours(self, operator, value):
        if operator not in ("=", "!=", "<", "<=", ">", ">="):
            return Domain.TRUE
        op_sql = {
            "=": "=",
            "!=": "!=",
            "<": "<",
            "<=": "<=",
            ">": ">",
            ">=": ">=",
        }[operator]
        return Domain.custom(
            to_sql=lambda model, alias, query: SQL(
                "EXTRACT(EPOCH FROM (COALESCE(%s.close_date, NOW() AT TIME ZONE 'UTC') "
                "- %s.create_date)) / 3600.0 " + op_sql + " %s",
                SQL.identifier(alias),
                SQL.identifier(alias),
                float(value),
            )
        )

    # ------------------------------------------------------------------
    # SLA Matching, Attainment & Rollups
    # ------------------------------------------------------------------

    def _sla_find_domain(self):
        teams = self.mapped("team_id").filtered("use_sla")
        if not teams:
            return Domain.FALSE
        return Domain([("active", "=", True), ("team_id", "in", teams.ids)])

    def _sla_find(self):
        slas = self.env["helpdesk.sla"].sudo().search(self._sla_find_domain())
        result = {ticket.id: self.env["helpdesk.sla"] for ticket in self}
        if not slas:
            return result
        slas_by_team = {}
        for sla in slas:
            slas_by_team.setdefault(sla.team_id.id, self.env["helpdesk.sla"])
            slas_by_team[sla.team_id.id] |= sla

        for ticket in self:
            if not ticket.team_id or not ticket.team_id.use_sla:
                continue
            team_slas = slas_by_team.get(ticket.team_id.id)
            if not team_slas:
                continue
            matched = self.env["helpdesk.sla"]
            for sla in team_slas:
                if (
                    sla.stage_id
                    and ticket.stage_id
                    and sla.stage_id.sequence < ticket.stage_id.sequence
                ):
                    continue
                criteria = sla._parse_criteria_domain()
                if criteria == Domain.TRUE or ticket.sudo().filtered_domain(criteria):
                    matched |= sla
            result[ticket.id] = matched
        return result

    def _sla_generate_status_values(self, slas, keep_reached=False):
        vals_list = []
        for ticket in self:
            target_slas = slas.get(ticket.id, self.env["helpdesk.sla"])
            existing_sla_ids = set(ticket.sla_status_ids.mapped("sla_id").ids)
            for sla in target_slas:
                if sla.id not in existing_sla_ids:
                    vals_list.append({"ticket_id": ticket.id, "sla_id": sla.id})
        return vals_list

    def _sla_apply(self, keep_reached=False):
        matched_map = self._sla_find()
        Status = self.env["helpdesk.sla.status"].sudo()
        to_remove = Status
        for ticket in self:
            valid_sla_ids = set(matched_map.get(ticket.id, self.env["helpdesk.sla"]).ids)
            for st in ticket.sla_status_ids.sudo():
                if st.sla_id.id not in valid_sla_ids:
                    if keep_reached and st.reached_datetime:
                        continue
                    to_remove |= st
        if to_remove:
            to_remove.unlink()
        create_vals = self._sla_generate_status_values(matched_map, keep_reached=keep_reached)
        if create_vals:
            Status.create(create_vals)
        self.invalidate_recordset(["sla_status_ids", "sla_ids"])
        self._sla_reach()
        return True

    def _sla_reach(self):
        now = fields.Datetime.now()
        for ticket in self:
            if not ticket.stage_id or not ticket.sla_status_ids:
                continue
            cur_seq = ticket.stage_id.sequence
            for st in ticket.sla_status_ids.sudo():
                target_stage = st.sla_stage_id or st.sla_id.stage_id
                if not target_stage:
                    continue
                if target_stage.sequence <= cur_seq:
                    if not st.reached_datetime:
                        st.write({"reached_datetime": now})
                elif st.reached_datetime:
                    st.write({"reached_datetime": False})

    @api.depends(
        "sla_status_ids",
        "sla_status_ids.deadline",
        "sla_status_ids.reached_datetime",
        "sla_status_ids.exceeded_hours",
        "team_id.resource_calendar_id",
    )
    def _compute_sla_rollups(self):
        now = fields.Datetime.now()
        for ticket in self:
            statuses = ticket.sla_status_ids
            if not statuses:
                ticket.sla_reached = False
                ticket.sla_reached_late = False
                ticket.sla_deadline = False
                ticket.sla_deadline_hours = 0.0
                continue
            reached = statuses.filtered("reached_datetime")
            ticket.sla_reached = bool(reached)
            reached_late = any(
                (st.reached_datetime and st.deadline and st.reached_datetime >= st.deadline)
                or (not st.reached_datetime and st.deadline and st.deadline <= now)
                for st in statuses
            )
            ticket.sla_reached_late = reached_late
            unreached_deadlines = [
                st.deadline for st in statuses if not st.reached_datetime and st.deadline
            ]
            earliest = min(unreached_deadlines) if unreached_deadlines else False
            ticket.sla_deadline = earliest
            if earliest:
                calendar = (
                    ticket.team_id.resource_calendar_id or ticket.company_id.resource_calendar_id
                )
                if calendar:
                    if earliest >= now:
                        ticket.sla_deadline_hours = calendar.get_work_hours_count(
                            now, earliest, compute_leaves=True
                        )
                    else:
                        ticket.sla_deadline_hours = -calendar.get_work_hours_count(
                            earliest, now, compute_leaves=True
                        )
                else:
                    ticket.sla_deadline_hours = (earliest - now).total_seconds() / 3600.0
            else:
                ticket.sla_deadline_hours = 0.0

    @api.depends("sla_reached", "sla_reached_late", "sla_deadline")
    def _compute_sla_fail_success(self):
        now = fields.Datetime.now()
        for ticket in self:
            overdue_open = bool(ticket.sla_deadline and ticket.sla_deadline < now)
            ticket.sla_fail = bool(ticket.sla_reached_late or overdue_open)
            ticket.sla_success = bool(ticket.sla_reached and not ticket.sla_fail)

    @staticmethod
    def _parse_bool_search(operator, value):
        if operator in ("in", "not in") and hasattr(value, "__iter__"):
            vals = set(value)
            if operator == "in":
                if True in vals and False not in vals:
                    return True
                if False in vals and True not in vals:
                    return False
                return None
            if False in vals and True not in vals:
                return True
            if True in vals and False not in vals:
                return False
            return None
        if operator == "=":
            return bool(value)
        if operator == "!=":
            return not bool(value)
        return None

    @api.model
    def _find_sla_fail(self, operator, value):
        want_fail = self._parse_bool_search(operator, value)
        if want_fail is None:
            return Domain.TRUE
        now = fields.Datetime.now()
        fail_dom = Domain(
            [
                "|",
                ("sla_reached_late", "=", True),
                "&",
                ("sla_deadline", "!=", False),
                ("sla_deadline", "<", now),
            ]
        )
        return fail_dom if want_fail else ~fail_dom

    @api.model
    def _find_sla_success(self, operator, value):
        want_ok = self._parse_bool_search(operator, value)
        if want_ok is None:
            return Domain.TRUE
        now = fields.Datetime.now()
        ok_dom = Domain(
            [
                ("sla_reached", "=", True),
                ("sla_reached_late", "=", False),
                "|",
                ("sla_deadline", "=", False),
                ("sla_deadline", ">=", now),
            ]
        )
        return ok_dom if want_ok else ~ok_dom

    # ------------------------------------------------------------------
    # Unanswered Detection
    # ------------------------------------------------------------------

    @api.depends("stage_id.fold", "oldest_unanswered_customer_message_date", "message_ids")
    def _calc_unanswered(self):
        for ticket in self:
            if ticket.fold:
                ticket.unanswered = False
            else:
                ticket.unanswered = bool(ticket.oldest_unanswered_customer_message_date)

    @api.model
    def _find_unanswered(self, operator, value):
        want = self._parse_bool_search(operator, value)
        if want is None:
            return Domain.TRUE
        dom = Domain(
            [
                ("stage_id.fold", "=", False),
                ("oldest_unanswered_customer_message_date", "!=", False),
            ]
        )
        return dom if want else ~dom

    # ------------------------------------------------------------------
    # Tag-Based Auto Assignment
    # ------------------------------------------------------------------

    def _assign_vals_by_tags(self, team, tag_ids, open_counts_override=None):
        if not team or not team.auto_assignment or team.assign_method != "tags" or not tag_ids:
            return False
        rules = (
            self.env["helpdesk.tag.assignment"]
            .sudo()
            .search([("team_id", "=", team.id), ("tag_id", "in", list(tag_ids))])
        )
        candidates = rules.mapped("user_ids").filtered("active")
        if not candidates:
            return False
        tiers = candidates._get_working_users_per_first_working_day()
        eligible = tiers[0] if tiers else candidates
        if open_counts_override is not None:
            counts = open_counts_override
        else:
            grouped = (
                self.env["helpdesk.ticket"]
                .sudo()
                ._read_group(
                    [
                        ("team_id", "=", team.id),
                        ("user_id", "in", eligible.ids),
                        ("stage_id.fold", "=", False),
                    ],
                    ["user_id"],
                    ["__count"],
                )
            )
            counts = {u.id: c for u, c in grouped}
        heap = [(counts.get(uid, 0), uid) for uid in sorted(eligible.ids)]
        heapq.heapify(heap)
        _cnt, chosen_id = heapq.heappop(heap)
        return chosen_id

    # ------------------------------------------------------------------
    # CRUD Lifecycle
    # ------------------------------------------------------------------

    def _post_sla_closure_note(self):
        obot = self.env.ref("base.partner_root", raise_if_not_found=False)
        for ticket in self:
            statuses = ticket.sla_status_ids.sudo().filtered("deadline")
            if not statuses:
                continue
            lines = []
            for st in statuses:
                hours = st.exceeded_hours or 0.0
                dur_str = format_duration(abs(hours))
                if hours > 0:
                    lines.append(
                        _(
                            "SLA %(name)s was exceeded by %(duration)s of working time.",
                            name=st.sla_id.name,
                            duration=dur_str,
                        )
                    )
                else:
                    lines.append(
                        _(
                            "SLA %(name)s was met %(duration)s ahead of deadline.",
                            name=st.sla_id.name,
                            duration=dur_str,
                        )
                    )
            body = Markup("<p>%s</p>") % Markup("<br/>").join(escape(line) for line in lines)
            ticket.sudo().message_post(
                body=body,
                author_id=obot.id if obot else False,
                subtype_xmlid="mail.mt_note",
            )

    def _send_stage_email(self, stage):
        if not stage or not stage.template_id:
            return
        for ticket in self:
            if ticket.partner_email or ticket.partner_id.email:
                stage.template_id.sudo().send_mail(ticket.id, force_send=False)

    def _send_ticket_rating_mail(self, force_send=False):
        for ticket in self:
            stage = ticket.stage_id
            if not stage or not stage.rating_active or not stage.rating_template_id:
                continue
            partner = ticket._rating_get_partner()
            if not partner or not partner.email:
                continue
            if partner == self.env.user.partner_id:
                continue
            ticket.rating_send_request(
                stage.rating_template_id.sudo(),
                lang=partner.lang,
                force_send=force_send,
            )

    def _unsubscribe_portal_users(self):
        for ticket in self:
            portal_partners = ticket.message_partner_ids.filtered(
                lambda p: p.user_ids and all(u.share for u in p.user_ids)
            )
            if portal_partners:
                ticket.sudo().message_unsubscribe(partner_ids=portal_partners.ids)

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        Team = self.env["helpdesk.team"].sudo()
        Stage = self.env["helpdesk.stage"].sudo()
        Partner = self.env["res.partner"].sudo()
        Seq = self.env["ir.sequence"].sudo()

        # Precompute batch auto-assignment state per team
        rotation_cursor = {}
        balanced_counts = {}

        for vals in vals_list:
            if not vals.get("ticket_ref"):
                vals["ticket_ref"] = Seq.next_by_code("helpdesk.ticket") or "00001"
            if not vals.get("team_id"):
                default_team = self._default_team_id()
                if default_team:
                    vals["team_id"] = (
                        default_team.id if hasattr(default_team, "id") else default_team
                    )
            team = Team.browse(vals["team_id"]) if vals.get("team_id") else Team

            # Resolve stage
            stage = Stage.browse(vals["stage_id"]) if vals.get("stage_id") else Stage
            if not stage and team:
                stage = team._determine_stage().get(team.id) or Stage
                if stage:
                    vals["stage_id"] = stage.id

            # Resolve customer partner from partner_email within team's company
            if not vals.get("partner_id") and vals.get("partner_email"):
                norm_email = email_normalize(vals["partner_email"])
                if norm_email:
                    company_id = team.company_id.id if team else self.env.company.id
                    found = Partner.search(
                        [
                            ("email_normalized", "=", norm_email),
                            "|",
                            ("company_id", "=", False),
                            ("company_id", "=", company_id),
                        ],
                        limit=1,
                    )
                    if not found:
                        found = Partner.create(
                            {
                                "name": vals.get("partner_name") or norm_email.split("@")[0],
                                "email": norm_email,
                                "company_id": company_id,
                            }
                        )
                    vals["partner_id"] = found.id

            # Batch-aware Auto-Assignment for open tickets
            is_folded = bool(stage and stage.fold)
            if not vals.get("user_id") and team and team.auto_assignment and not is_folded:
                if team.assign_method == "tags":
                    # Extract tag IDs from x2many commands
                    raw_tags = vals.get("tag_ids") or []
                    tag_ids = []
                    for cmd in raw_tags:
                        if isinstance(cmd, (list, tuple)) and cmd:
                            if cmd[0] == 4 and len(cmd) > 1:
                                tag_ids.append(cmd[1])
                            elif cmd[0] == 6 and len(cmd) > 2:
                                tag_ids.extend(cmd[2])
                    if tag_ids:
                        if team.id not in balanced_counts:
                            grouped = self.sudo()._read_group(
                                [("team_id", "=", team.id), ("stage_id.fold", "=", False)],
                                ["user_id"],
                                ["__count"],
                            )
                            balanced_counts[team.id] = {u.id: c for u, c in grouped if u}
                        chosen_uid = self._assign_vals_by_tags(
                            team, tag_ids, open_counts_override=balanced_counts[team.id]
                        )
                        if chosen_uid:
                            vals["user_id"] = chosen_uid
                            balanced_counts[team.id][chosen_uid] = (
                                balanced_counts[team.id].get(chosen_uid, 0) + 1
                            )
                else:
                    members = team.member_ids.filtered("active")
                    if members:
                        tiers = members._get_working_users_per_first_working_day()
                        eligible = tiers[0] if tiers else members
                        ordered_ids = sorted(eligible.ids)
                        if team.assign_method == "randomly":
                            if team.id not in rotation_cursor:
                                last_t = self.sudo().search(
                                    [("team_id", "=", team.id), ("user_id", "in", ordered_ids)],
                                    order="create_date desc, id desc",
                                    limit=1,
                                )
                                if last_t and last_t.user_id.id in ordered_ids:
                                    idx = (ordered_ids.index(last_t.user_id.id) + 1) % len(
                                        ordered_ids
                                    )
                                else:
                                    idx = 0
                                rotation_cursor[team.id] = idx
                            idx = rotation_cursor[team.id]
                            vals["user_id"] = ordered_ids[idx]
                            rotation_cursor[team.id] = (idx + 1) % len(ordered_ids)
                        elif team.assign_method == "balanced":
                            if team.id not in balanced_counts:
                                grouped = self.sudo()._read_group(
                                    [
                                        ("team_id", "=", team.id),
                                        ("user_id", "in", ordered_ids),
                                        ("stage_id.fold", "=", False),
                                    ],
                                    ["user_id"],
                                    ["__count"],
                                )
                                balanced_counts[team.id] = {u.id: c for u, c in grouped if u}
                            counts = balanced_counts[team.id]
                            heap = [(counts.get(uid, 0), uid) for uid in ordered_ids]
                            heapq.heapify(heap)
                            _cnt, chosen_uid = heapq.heappop(heap)
                            vals["user_id"] = chosen_uid
                            counts[chosen_uid] = counts.get(chosen_uid, 0) + 1

            if vals.get("user_id") and not vals.get("assign_date"):
                vals["assign_date"] = now
            if is_folded and not vals.get("close_date"):
                vals["close_date"] = now
            if not is_folded and "oldest_unanswered_customer_message_date" not in vals:
                vals["oldest_unanswered_customer_message_date"] = now

        tickets = super().create(vals_list)
        for ticket in tickets:
            if ticket.partner_id:
                ticket.sudo().message_subscribe(partner_ids=[ticket.partner_id.id])
            ticket.sudo()._portal_ensure_token()
        tickets.sudo()._sla_apply(keep_reached=False)
        for ticket in tickets:
            if ticket.stage_id and ticket.stage_id.template_id:
                ticket._send_stage_email(ticket.stage_id)
        return tickets

    def write(self, vals):
        now = fields.Datetime.now()
        old_stages = {t.id: t.stage_id for t in self}
        old_folded = {t.id: t.fold for t in self}
        old_unassigned = {t.id: not bool(t.user_id) for t in self}

        write_vals = dict(vals)
        if "stage_id" in write_vals:
            write_vals.setdefault("date_last_stage_update", now)
            write_vals.setdefault("kanban_state", "normal")

        res = super().write(write_vals)

        # First assignment timestamp
        if write_vals.get("user_id"):
            newly_assigned = self.filtered(lambda t: not t.assign_date)
            if newly_assigned:
                super(HelpdeskTicket, newly_assigned).write({"assign_date": now})

        # Partner auto-subscription
        if write_vals.get("partner_id"):
            for ticket in self:
                if ticket.partner_id:
                    ticket.sudo().message_subscribe(partner_ids=[ticket.partner_id.id])

        # Tag-based auto-assignment when tags added to an unassigned open ticket
        if "tag_ids" in write_vals and not write_vals.get("user_id"):
            for ticket in self:
                if (
                    old_unassigned.get(ticket.id)
                    and not ticket.user_id
                    and not ticket.fold
                    and ticket.team_id
                    and ticket.team_id.auto_assignment
                    and ticket.team_id.assign_method == "tags"
                    and ticket.tag_ids
                ):
                    chosen_uid = ticket._assign_vals_by_tags(ticket.team_id, ticket.tag_ids.ids)
                    if chosen_uid:
                        super(HelpdeskTicket, ticket).write(
                            {"user_id": chosen_uid, "assign_date": ticket.assign_date or now}
                        )

        # Stage transitions
        if "stage_id" in write_vals:
            moved_to_folded = self.env["helpdesk.ticket"]
            moved_to_open = self.env["helpdesk.ticket"]
            changed_stage = self.env["helpdesk.ticket"]
            for ticket in self:
                if ticket.stage_id != old_stages.get(ticket.id):
                    changed_stage |= ticket
                    if ticket.fold and not old_folded.get(ticket.id):
                        moved_to_folded |= ticket
                    elif not ticket.fold and old_folded.get(ticket.id):
                        moved_to_open |= ticket

            if moved_to_folded:
                for ticket in moved_to_folded:
                    patch = {"oldest_unanswered_customer_message_date": False}
                    if not ticket.close_date:
                        patch["close_date"] = now
                    super(HelpdeskTicket, ticket).write(patch)
            if moved_to_open:
                super(HelpdeskTicket, moved_to_open).write(
                    {"close_date": False, "closed_by_partner": False}
                )

            # Recompute SLA attainment & deadlines after stage change
            self.sudo()._sla_apply(keep_reached=True)

            if moved_to_folded:
                moved_to_folded._post_sla_closure_note()
                moved_to_folded._send_ticket_rating_mail()
            for ticket in changed_stage:
                if ticket.stage_id:
                    ticket._send_stage_email(ticket.stage_id)
        elif {"team_id", "priority", "tag_ids", "partner_id", "active"}.intersection(write_vals):
            self.sudo()._sla_apply(keep_reached=True)

        return res

    # ------------------------------------------------------------------
    # Inbound Email Gateway & Chatter Hooks
    # ------------------------------------------------------------------

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        defaults = dict(custom_values or {})
        team_id = defaults.get("team_id") or self.env.context.get("default_team_id")
        team = (
            self.env["helpdesk.team"].sudo().browse(team_id) if team_id else self._default_team_id()
        )
        company_id = team.company_id.id if team else self.env.company.id

        email_from = msg_dict.get("email_from") or ""
        norm_from = email_normalize(email_from)
        partner_id = defaults.get("partner_id") or msg_dict.get("author_id")
        Partner = self.env["res.partner"].sudo()
        if not partner_id and norm_from:
            partner = Partner.search(
                [
                    ("email_normalized", "=", norm_from),
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", company_id),
                ],
                limit=1,
            )
            if not partner:
                display = email_from.split("<")[0].strip().strip('"') or norm_from.split("@")[0]
                partner = Partner.create(
                    {"name": display, "email": norm_from, "company_id": company_id}
                )
            partner_id = partner.id

        defaults.setdefault("name", msg_dict.get("subject") or _("No Subject"))
        if team:
            defaults.setdefault("team_id", team.id)
        if partner_id:
            defaults["partner_id"] = partner_id
        if norm_from:
            defaults["partner_email"] = norm_from
        if not defaults.get("description") and msg_dict.get("body"):
            defaults["description"] = _strip_quotes_and_signature(msg_dict.get("body"))

        cleaned_msg = dict(msg_dict)
        if norm_from:
            cleaned_msg["email_from"] = norm_from
        ticket = super().message_new(cleaned_msg, custom_values=defaults)

        # Auto-subscribe recognized To/CC partners
        cc_emails = []
        for hdr in (msg_dict.get("to") or "", msg_dict.get("cc") or ""):
            for part in hdr.split(","):
                addr = email_normalize(part)
                if addr and addr != norm_from:
                    cc_emails.append(addr)
        if cc_emails:
            cc_partners = Partner.search(
                [
                    ("email_normalized", "in", cc_emails),
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", company_id),
                ]
            )
            if cc_partners:
                ticket.sudo().message_subscribe(partner_ids=cc_partners.ids)
        return ticket

    def message_update(self, msg_dict, update_vals=None):
        res = super().message_update(msg_dict, update_vals=update_vals)
        Partner = self.env["res.partner"].sudo()
        extra_emails = []
        for hdr in (msg_dict.get("to") or "", msg_dict.get("cc") or ""):
            for part in hdr.split(","):
                addr = email_normalize(part)
                if addr:
                    extra_emails.append(addr)
        if extra_emails:
            for ticket in self:
                partners = Partner.search(
                    [
                        ("email_normalized", "in", extra_emails),
                        "|",
                        ("company_id", "=", False),
                        ("company_id", "=", ticket.company_id.id),
                    ]
                )
                if partners:
                    ticket.sudo().message_subscribe(partner_ids=partners.ids)
        return res

    def _message_post_after_hook(self, message, msg_vals=None):
        if self.partner_email and not self.partner_id:
            norm = email_normalize(self.partner_email)
            if norm:
                partner = (
                    self.env["res.partner"]
                    .sudo()
                    .search(
                        [
                            ("email_normalized", "=", norm),
                            "|",
                            ("company_id", "=", False),
                            ("company_id", "=", self.company_id.id),
                        ],
                        limit=1,
                    )
                )
                if partner:
                    self.sudo().write({"partner_id": partner.id})
        if msg_vals is not None:
            return super()._message_post_after_hook(message, msg_vals)
        return super()._message_post_after_hook(message)

    def _track_subtype(self, init_values):
        self.ensure_one()
        if "stage_id" in init_values:
            return self.env.ref("helpdesk.mt_ticket_stage")
        return super()._track_subtype(init_values)

    def _track_template_parameters(self, changes):
        res = super()._track_template_parameters(changes)
        return res

    def website_form_input_filter(self, request, values):
        if values.get("name"):
            values["name"] = values["name"].strip()
        return values

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_customer_preview(self):
        self.ensure_one()
        if self.team_privacy_visibility != "portal" or not self.partner_id:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "title": _("Customer Preview Unavailable"),
                    "message": _(
                        "Customer preview requires a customer assigned to the ticket and a team "
                        "with Public (Portal) visibility."
                    ),
                    "sticky": False,
                },
            }
        return {
            "type": "ir.actions.act_url",
            "url": self.get_portal_url(),
            "target": "self",
        }

    def action_open_helpdesk_ticket(self):
        self.ensure_one()
        partner = self.commercial_partner_id or self.partner_id
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_tree"
        )
        action["domain"] = [("partner_id", "child_of", partner.id), ("id", "!=", self.id)]
        action["context"] = {"default_partner_id": self.partner_id.id}
        return action

    def action_open_ratings(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.rating_rating_action_helpdesk"
        )
        action["domain"] = [
            ("res_model", "=", "helpdesk.ticket"),
            ("res_id", "=", self.id),
            ("consumed", "=", True),
        ]
        if self.rating_count == 1:
            rating = self.rating_ids.filtered("consumed")[:1]
            if rating:
                action["views"] = [(False, "form")]
                action["res_id"] = rating.id
        return action

    @api.model
    def create_action(self, vals):
        ticket = self.create(vals)
        return {
            "type": "ir.actions.act_window",
            "res_model": "helpdesk.ticket",
            "res_id": ticket.id,
            "view_mode": "form",
            "target": "current",
        }
