# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC, datetime, timedelta

from odoo import _, api, models
from odoo import fields as of

from .maintenance_models import _MAX_SLOT_DAYS, _merge_spans, _to_naive_utc, merge_unavailable_spans

_WC_MODEL = "mrp.workcenter"
_EQUIP_MODEL = "maintenance.equipment"
_REQ_MODEL = "maintenance.request"
_MO_MODEL = "mrp.production"
_WO_MODEL = "mrp.workorder"
_LEAVE_MODEL = "resource.calendar.leaves"


class MaintainedWorkcenter(models.Model):
    _name = _WC_MODEL
    _inherit = [_WC_MODEL, "maintenance.mixin", "mail.thread", "mail.activity.mixin"]

    equipment_ids = of.One2many(
        _EQUIP_MODEL,
        "workcenter_id",
        string="Equipment",
        check_company=True,
    )
    maintenance_ids = of.One2many(
        _REQ_MODEL,
        "workcenter_id",
        string="Maintenance Requests",
        domain=[("maintenance_for", "=", "workcenter")],
    )
    technician_user_id = of.Many2one("res.users", string="Technician", tracking=True)

    def _get_workorders_intervals(
        self, start_dt: datetime, end_dt: datetime
    ) -> list[tuple[datetime, datetime]]:
        self.ensure_one()
        start_naive = _to_naive_utc(start_dt)
        end_naive = _to_naive_utc(end_dt)
        spans: list[tuple[datetime, datetime]] = []
        wos = (
            self.env[_WO_MODEL]
            .sudo()
            .search(
                [
                    ("workcenter_id", "=", self.id),
                    ("state", "not in", ("done", "cancel")),
                    ("date_start", "!=", False),
                    ("date_finished", "!=", False),
                    ("date_start", "<", end_naive),
                    ("date_finished", ">", start_naive),
                ]
            )
        )
        for wo in wos:
            spans.append((max(wo.date_start, start_naive), min(wo.date_finished, end_naive)))
        if self.resource_id:
            leave_dom = [
                ("resource_id", "=", self.resource_id.id),
                ("date_from", "<", end_naive),
                ("date_to", ">", start_naive),
            ]
            if "workorder_id" in self.env[_LEAVE_MODEL]._fields:
                leave_dom.append(("workorder_id", "!=", False))
            else:
                maint_leave_ids = (
                    self.env[_REQ_MODEL]
                    .sudo()
                    .search([("workcenter_id", "=", self.id), ("leave_ids", "!=", False)])
                    .mapped("leave_ids")
                    .ids
                )
                if maint_leave_ids:
                    leave_dom.append(("id", "not in", maint_leave_ids))
            wo_leaves = self.env[_LEAVE_MODEL].sudo().search(leave_dom)
            for lv in wo_leaves:
                spans.append((max(lv.date_from, start_naive), min(lv.date_to, end_naive)))
        return _merge_spans(spans)

    def _get_maintenances_intervals(
        self, start_dt: datetime, end_dt: datetime, exclude_request_id: int = 0
    ) -> list[tuple[datetime, datetime]]:
        self.ensure_one()
        start_naive = _to_naive_utc(start_dt)
        end_naive = _to_naive_utc(end_dt)
        spans: list[tuple[datetime, datetime]] = []
        dom = [
            ("workcenter_id", "=", self.id),
            ("maintenance_for", "=", "workcenter"),
            ("state", "not in", ("done", "cancelled")),
        ]
        if exclude_request_id:
            dom.append(("id", "!=", exclude_request_id))
        active_reqs = self.env[_REQ_MODEL].sudo().search(dom)
        for lv in active_reqs.mapped("leave_ids"):
            if (
                lv.date_from
                and lv.date_to
                and lv.date_from < end_naive
                and lv.date_to > start_naive
            ):
                spans.append((max(lv.date_from, start_naive), min(lv.date_to, end_naive)))
        for req in active_reqs.filtered("schedule_date"):
            req_end = req.schedule_end or (req.schedule_date + timedelta(hours=req.duration or 1.0))
            if req.schedule_date < end_naive and req_end > start_naive:
                spans.append((max(req.schedule_date, start_naive), min(req_end, end_naive)))
        return _merge_spans(spans)

    def _get_first_flexible_available_slot(
        self, start_dt: datetime, duration_hours: float, exclude_request_id: int = 0
    ) -> tuple[datetime | None, datetime | None]:
        self.ensure_one()
        duration = timedelta(hours=max(duration_hours, 0.25))
        cursor = _to_naive_utc(start_dt)
        horizon = cursor + timedelta(days=_MAX_SLOT_DAYS)
        busy = _merge_spans(
            self._get_workorders_intervals(cursor, horizon)
            + self._get_maintenances_intervals(
                cursor, horizon, exclude_request_id=exclude_request_id
            )
        )
        for busy_start, busy_end in busy:
            candidate_end = cursor + duration
            if candidate_end <= busy_start:
                return (cursor, candidate_end)
            if cursor < busy_end:
                cursor = busy_end
            if cursor + duration > horizon:
                return (None, None)
        if cursor + duration <= horizon:
            return (cursor, cursor + duration)
        return (None, None)

    @api.model
    def _get_gantt_unavailability(
        self,
        workcenter_ids: list[int],
        period_start,
        period_stop,
        from_model: str = _REQ_MODEL,
    ) -> dict:
        if not workcenter_ids or not period_start or not period_stop:
            return {}
        start_naive = _to_naive_utc(of.Datetime.to_datetime(period_start))
        stop_naive = _to_naive_utc(of.Datetime.to_datetime(period_stop))
        start_utc = start_naive.replace(tzinfo=UTC)
        stop_utc = stop_naive.replace(tzinfo=UTC)
        result: dict[int, list[dict[str, datetime]]] = {}
        workcenters = self.sudo().browse(workcenter_ids).exists()
        for wc in workcenters:
            spans: list[tuple[datetime, datetime]] = []
            if wc.resource_id:
                cal_map = wc.resource_id._get_unavailable_intervals(start_utc, stop_utc)
                for interval in cal_map.get(wc.resource_id.id, ()):
                    b_start, b_stop = interval[0], interval[1]
                    spans.append(
                        (
                            max(_to_naive_utc(b_start), start_naive),
                            min(_to_naive_utc(b_stop), stop_naive),
                        )
                    )
            if from_model == _REQ_MODEL:
                spans.extend(wc._get_workorders_intervals(start_naive, stop_naive))
            elif from_model == _WO_MODEL:
                spans.extend(wc._get_maintenances_intervals(start_naive, stop_naive))
            result[wc.id] = merge_unavailable_spans(spans)
        return result


class MaintenanceProduction(models.Model):
    _inherit = _MO_MODEL

    request_ids = of.One2many(_REQ_MODEL, "production_id", string="Maintenance Requests")
    maintenance_count = of.Integer(
        string="Maintenance Count",
        compute="_compute_maintenance_count",
    )

    @api.depends("request_ids")
    def _compute_maintenance_count(self) -> None:
        for mo in self:
            mo.maintenance_count = len(mo.request_ids)

    def button_maintenance_req(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("New Maintenance Request"),
            "res_model": _REQ_MODEL,
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_production_id": self.id,
                "default_company_id": self.company_id.id,
            },
        }

    def open_maintenance_request_mo(self) -> dict:
        self.ensure_one()
        reqs = self.request_ids
        action = {
            "type": "ir.actions.act_window",
            "name": _("Maintenance Requests"),
            "res_model": _REQ_MODEL,
            "context": {
                "default_production_id": self.id,
                "default_company_id": self.company_id.id,
            },
        }
        if len(reqs) == 1:
            action.update({"view_mode": "form", "res_id": reqs.id})
        else:
            action.update({"view_mode": "kanban,list,form", "domain": [("id", "in", reqs.ids)]})
        return action


class MaintenanceWorkorder(models.Model):
    _inherit = _WO_MODEL

    def button_maintenance_req(self) -> dict:
        self.ensure_one()
        form_view = self.env.ref("maintenance.hr_equipment_request_view_form")
        return {
            "type": "ir.actions.act_window",
            "name": _("New Maintenance Request"),
            "res_model": _REQ_MODEL,
            "view_mode": "form",
            "views": [(form_view.id, "form")],
            "target": "new",
            "context": {
                "default_maintenance_for": "workcenter",
                "default_workcenter_id": self.workcenter_id.id,
                "default_workorder_id": self.id,
                "default_production_id": self.production_id.id,
                "default_company_id": self.company_id.id,
                "discard_on_footer_button": True,
            },
        }

    @api.model
    def _gantt_unavailability(
        self, group_field, record_ids, period_start, period_stop, scale_name
    ) -> dict:
        if group_field == "workcenter_id":
            return self.env[_WC_MODEL]._get_gantt_unavailability(
                record_ids, period_start, period_stop, from_model=_WO_MODEL
            )
        return super()._gantt_unavailability(
            group_field, record_ids, period_start, period_stop, scale_name
        )
