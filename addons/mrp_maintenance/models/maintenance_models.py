# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC, datetime, timedelta

from dateutil.relativedelta import relativedelta
from odoo import Command, _, api, models
from odoo import fields as of
from odoo.exceptions import UserError

_STAGE_MODEL = "maintenance.stage"
_EQUIP_MODEL = "maintenance.equipment"
_REQ_MODEL = "maintenance.request"
_WC_MODEL = "mrp.workcenter"
_MO_MODEL = "mrp.production"
_WO_MODEL = "mrp.workorder"
_LEAVE_MODEL = "resource.calendar.leaves"
_MAX_SLOT_DAYS = 700
_LEAVE_TRIGGERS = frozenset(
    {
        "maintenance_for",
        "workcenter_id",
        "block_workcenter",
        "recurring_leaves_count",
        "recurring_maintenance",
        "repeat_interval",
        "repeat_unit",
        "repeat_type",
        "repeat_until",
        "schedule_date",
        "schedule_end",
        "stage_id",
        "state",
        "maintenance_type",
    }
)


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def _merge_spans(spans: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    cleaned = sorted((s, e) for s, e in spans if s and e and s < e)
    if not cleaned:
        return []
    merged = [cleaned[0]]
    for start, stop in cleaned[1:]:
        prev_s, prev_e = merged[-1]
        if start <= prev_e:
            merged[-1] = (prev_s, max(prev_e, stop))
        else:
            merged.append((start, stop))
    return merged


class MrpMaintenanceStage(models.Model):
    _inherit = _STAGE_MODEL

    create_leaves = of.Boolean(string="Request Confirmed", default=True)

    def write(self, vals: dict) -> bool:
        toggled = "create_leaves" in vals
        res = super().write(vals)
        if toggled:
            wc_requests = self.env[_REQ_MODEL].search(
                [("stage_id", "in", self.ids), ("maintenance_for", "=", "workcenter")]
            )
            if wc_requests:
                wc_requests._recreate_leaves(raise_on_conflict=False)
        return res


class MrpMaintenanceEquipment(models.Model):
    _inherit = _EQUIP_MODEL
    _check_company_auto = True

    workcenter_id = of.Many2one(
        _WC_MODEL,
        string="Work Center",
        check_company=True,
        index="btree_not_null",
    )

    def button_mrp_workcenter(self) -> dict:
        self.ensure_one()
        form_view = self.env.ref("mrp.mrp_workcenter_view")
        return {
            "type": "ir.actions.act_window",
            "name": _("Work Center"),
            "res_model": _WC_MODEL,
            "res_id": self.workcenter_id.id,
            "view_mode": "form",
            "views": [(form_view.id, "form")],
            "target": "current",
        }


class MrpMaintenanceRequest(models.Model):
    _inherit = _REQ_MODEL
    _check_company_auto = True

    production_id = of.Many2one(
        _MO_MODEL,
        string="Manufacturing Order",
        check_company=True,
        index="btree_not_null",
    )
    workorder_id = of.Many2one(
        _WO_MODEL,
        string="Work Order",
        check_company=True,
    )
    production_company_id = of.Many2one(
        "res.company",
        related="production_id.company_id",
        string="Production Company",
        readonly=True,
    )
    maintenance_for = of.Selection(
        [("equipment", "Equipment"), ("workcenter", "Work Center")],
        string="For",
        default="equipment",
        required=True,
    )
    equipment_id = of.Many2one(
        _EQUIP_MODEL,
        string="Equipment",
        compute="_compute_equipment_id",
        store=True,
        readonly=False,
        group_expand="_read_group_equipment_id",
    )
    workcenter_id = of.Many2one(
        _WC_MODEL,
        string="Work Center",
        compute="_compute_workcenter_id",
        store=True,
        readonly=False,
        check_company=True,
        index="btree_not_null",
        group_expand="_read_group_workcenter_id",
    )
    block_workcenter = of.Boolean(string="Block Workcenter")
    recurring_leaves_count = of.Integer(string="Additional Leaves to Plan Ahead", default=0)
    leave_ids = of.Many2many(
        _LEAVE_MODEL,
        "mrp_maintenance_request_leave_rel",
        "request_id",
        "leave_id",
        string="Leaves",
        copy=False,
    )

    @api.depends("maintenance_for")
    def _compute_equipment_id(self) -> None:
        for req in self:
            if req.maintenance_for == "workcenter":
                req.equipment_id = False

    @api.depends("maintenance_for", "equipment_id", "equipment_id.workcenter_id")
    def _compute_workcenter_id(self) -> None:
        for req in self:
            if req.maintenance_for == "equipment":
                req.workcenter_id = req.equipment_id.workcenter_id

    @api.depends("workcenter_id", "workcenter_id.maintenance_team_id")
    def _compute_maintenance_team_id(self) -> None:
        super()._compute_maintenance_team_id()
        for req in self:
            if req.workcenter_id and req.workcenter_id.maintenance_team_id:
                req.maintenance_team_id = req.workcenter_id.maintenance_team_id

    @api.depends("maintenance_for", "workcenter_id", "workcenter_id.technician_user_id")
    def _compute_user_ids(self) -> None:
        super()._compute_user_ids()
        for req in self:
            if req.maintenance_for == "workcenter" and req.workcenter_id.technician_user_id:
                req.user_ids = [Command.set(req.workcenter_id.technician_user_id.ids)]

    @api.model
    def _read_group_workcenter_id(self, stages_or_recs, search_domain):
        allowed_cos = [*self.env.companies.ids, False]
        return self.env[_WC_MODEL].search([("company_id", "in", allowed_cos)])

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        for vals in vals_list:
            if vals.get("workcenter_id") and not vals.get("maintenance_team_id"):
                wc = self.env[_WC_MODEL].browse(vals["workcenter_id"])
                if wc.maintenance_team_id:
                    vals["maintenance_team_id"] = wc.maintenance_team_id.id
            if vals.get("production_id") and not vals.get("company_id"):
                mo = self.env[_MO_MODEL].browse(vals["production_id"])
                if mo.company_id:
                    vals["company_id"] = mo.company_id.id
        records = super().create(vals_list)
        if not self.env.context.get("skip_recreate_leaves"):
            auto_shift = bool(self.env.context.get("mrp_maintenance_auto_shift"))
            records.filtered(
                lambda r: r.block_workcenter or r.maintenance_for == "workcenter"
            )._recreate_leaves(raise_on_conflict=not auto_shift)
        return records

    def write(self, vals: dict) -> bool:
        res = super().write(vals)
        if not self.env.context.get("skip_recreate_leaves") and _LEAVE_TRIGGERS.intersection(vals):
            auto_shift = bool(self.env.context.get("mrp_maintenance_auto_shift"))
            self._recreate_leaves(raise_on_conflict=not auto_shift)
        return res

    def copy(self, default: dict | None = None):
        return super(
            MrpMaintenanceRequest, self.with_context(mrp_maintenance_auto_shift=True)
        ).copy(default=default)

    def unlink(self) -> bool:
        orphan_leaves = self.sudo().mapped("leave_ids")
        res = super().unlink()
        if orphan_leaves:
            orphan_leaves.exists().unlink()
        return res

    def cancel_equipment_request(self):
        res = super().cancel_equipment_request()
        orphan_leaves = self.sudo().mapped("leave_ids")
        self.with_context(skip_recreate_leaves=True).write(
            {"block_workcenter": False, "recurring_leaves_count": 0, "leave_ids": [Command.clear()]}
        )
        if orphan_leaves:
            orphan_leaves.exists().unlink()
        return res

    def _clear_allocated_leaves(self) -> None:
        leaves = self.sudo().mapped("leave_ids")
        if leaves:
            self.with_context(skip_recreate_leaves=True).write({"leave_ids": [Command.clear()]})
            leaves.exists().unlink()

    def _planned_occurrence_starts(self) -> list[datetime]:
        self.ensure_one()
        starts = [self.schedule_date]
        extra = max(0, int(self.recurring_leaves_count or 0))
        if (
            extra <= 0
            or self.maintenance_type != "preventive"
            or not self.recurring_maintenance
            or not self.repeat_interval
            or not self.repeat_unit
        ):
            return starts
        cursor = self.schedule_date
        delta_key = f"{self.repeat_unit}s"
        for _idx in range(extra):
            cursor = cursor + relativedelta(**{delta_key: self.repeat_interval})
            if (
                self.repeat_type == "until"
                and self.repeat_until
                and cursor.date() > self.repeat_until
            ):
                break
            starts.append(cursor)
        return starts

    def _recreate_leaves(self, raise_on_conflict: bool = True) -> None:
        leave_env = self.env[_LEAVE_MODEL].sudo()
        for req in self:
            req._clear_allocated_leaves()
            if not req.block_workcenter:
                continue
            if req.maintenance_for != "workcenter":
                continue
            if not req.workcenter_id:
                raise UserError(
                    _(
                        "Select a work center on maintenance request '%s' before enabling "
                        "work-center blocking.",
                        req.display_name,
                    )
                )
            if (
                req.state in ("done", "cancelled")
                or not req.stage_id.create_leaves
                or not req.schedule_date
            ):
                continue
            wc = req.workcenter_id
            raw_end = req.schedule_end or (req.schedule_date + timedelta(hours=req.duration or 1.0))
            duration_hours = max((raw_end - req.schedule_date).total_seconds() / 3600.0, 0.25)
            cal = wc.resource_calendar_id or wc.company_id.resource_calendar_id
            created_ids = []
            for idx, desired_start in enumerate(req._planned_occurrence_starts()):
                slot_start, slot_end = wc._get_first_flexible_available_slot(
                    desired_start, duration_hours, exclude_request_id=req.id
                )
                if not slot_start:
                    if raise_on_conflict and idx == 0:
                        raise UserError(
                            _(
                                "No open interval exists on work center '%(wc)s' within "
                                "%(days)d days because manufacturing work orders already fill "
                                "the requested schedule.",
                                wc=wc.display_name,
                                days=_MAX_SLOT_DAYS,
                            )
                        )
                    req.activity_schedule(
                        "mail.mail_activity_data_warning",
                        summary=_("Maintenance blocking slot unavailable"),
                        note=_(
                            "Could not reserve a blocking window on %(wc)s starting %(dt)s "
                            "within the %(days)d-day lookahead horizon.",
                            wc=wc.display_name,
                            dt=of.Datetime.to_string(desired_start),
                            days=_MAX_SLOT_DAYS,
                        ),
                    )
                    continue
                shifted = slot_start != desired_start
                if shifted and raise_on_conflict and idx == 0:
                    raise UserError(
                        _(
                            "Work center '%(wc)s' is already booked by planned manufacturing "
                            "work orders during %(start)s – %(end)s.",
                            wc=wc.display_name,
                            start=of.Datetime.to_string(desired_start),
                            end=of.Datetime.to_string(
                                desired_start + timedelta(hours=duration_hours)
                            ),
                        )
                    )
                leave_vals = {
                    "name": req.name or _("Work Center Maintenance"),
                    "calendar_id": cal.id if cal else False,
                    "resource_id": wc.resource_id.id if wc.resource_id else False,
                    "company_id": req.company_id.id,
                    "date_from": slot_start,
                    "date_to": slot_end,
                }
                if "count_as" in leave_env._fields:
                    leave_vals["count_as"] = "absence"
                leave = leave_env.create(leave_vals)
                created_ids.append(leave.id)
                if idx == 0 and shifted:
                    req.with_context(skip_recreate_leaves=True).write(
                        {"schedule_date": slot_start, "schedule_end": slot_end}
                    )
                    req.activity_schedule(
                        "mail.mail_activity_data_warning",
                        summary=_("Recurring maintenance shifted to next open slot"),
                        note=_(
                            "Planned slot %(orig)s collided with active manufacturing orders on "
                            "%(wc)s; reserved %(new_dt)s instead.",
                            orig=of.Datetime.to_string(desired_start),
                            wc=wc.display_name,
                            new_dt=of.Datetime.to_string(slot_start),
                        ),
                    )
            if created_ids:
                req.with_context(skip_recreate_leaves=True).write(
                    {"leave_ids": [Command.set(created_ids)]}
                )

    @api.model
    def _gantt_unavailability(
        self, group_field, record_ids, period_start, period_stop, scale_name
    ) -> dict:
        if group_field == "workcenter_id":
            return self.env[_WC_MODEL]._get_gantt_unavailability(
                record_ids, period_start, period_stop, from_model=_REQ_MODEL
            )
        return super()._gantt_unavailability(
            group_field, record_ids, period_start, period_stop, scale_name
        )


def merge_unavailable_spans(
    spans: list[tuple[datetime, datetime]],
) -> list[dict[str, datetime]]:
    return [{"start": _to_naive_utc(s), "stop": _to_naive_utc(e)} for s, e in _merge_spans(spans)]
