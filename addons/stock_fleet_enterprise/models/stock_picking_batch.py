# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, models
from odoo import fields as of

_BATCH_MODEL = "stock.picking.batch"
_MAP_ACTION_XMLID = "stock_fleet_enterprise.stock_picking_action_view_map"
_PLAN_VIEW_XMLID = "stock_fleet_enterprise.stock_picking_batch_view_form_plan_batch"
_RETAINED_SINGLE_GROUPS = ("user_id", "dock_id")
_LOOKBACK_DAYS = 30


class DispatchPickingBatch(models.Model):
    _inherit = _BATCH_MODEL

    def action_picking_map_view(self) -> dict:
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(_MAP_ACTION_XMLID)
        action["domain"] = [("id", "in", self.picking_ids.ids)]
        action["context"] = {
            "active_model": _BATCH_MODEL,
            "active_id": self.id,
            "hide_routing_notice": True,
        }
        return action

    def action_open_batch_from_gantt_view(self) -> dict:
        self.ensure_one()
        form_view = self.env.ref(_PLAN_VIEW_XMLID)
        return {
            "type": "ir.actions.act_window",
            "name": _("Plan Batch"),
            "res_model": _BATCH_MODEL,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(form_view.id, "form")],
            "target": "new",
            "context": dict(self.env.context),
        }

    @api.model
    @api.readonly
    def get_gantt_data(
        self,
        domain,
        groupby,
        read_specification,
        limit=None,
        offset=0,
        unavailability_fields=None,
        progress_bar_fields=None,
        start_date=None,
        stop_date=None,
        scale=None,
    ) -> dict:
        fwd_kwargs = {
            "limit": limit,
            "offset": offset,
            "unavailability_fields": unavailability_fields,
            "progress_bar_fields": progress_bar_fields,
            "start_date": start_date,
            "stop_date": stop_date,
            "scale": scale,
        }
        payload = super().get_gantt_data(domain, groupby, read_specification, **fwd_kwargs)
        group_cols = list(groupby or [])
        if len(group_cols) != 1 or group_cols[0] not in _RETAINED_SINGLE_GROUPS:
            return payload
        col = group_cols[0]
        since_dt = of.Datetime.now() - timedelta(days=_LOOKBACK_DAYS)
        recent_dom = [(col, "!=", False), ("scheduled_date", ">", since_dt)]
        if stop_date:
            stop_dt = of.Datetime.to_datetime(stop_date)
            recent_dom.append(("end_date", "<", stop_dt))
        recent_records = self.search(recent_dom).mapped(col)
        present_ids = set()
        for grp in payload.get("groups", []):
            val = grp.get(col)
            if val:
                present_ids.add(val[0] if isinstance(val, (list, tuple)) else val)
        added = 0
        for rec in recent_records:
            if rec.id not in present_ids:
                payload["groups"].append({col: (rec.id, rec.display_name), "__record_ids": []})
                present_ids.add(rec.id)
                added += 1
        if added:
            payload["length"] = payload.get("length", 0) + added
        return payload
