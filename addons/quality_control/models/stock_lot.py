# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models


class StockLot(models.Model):
    _inherit = "stock.lot"

    quality_check_qty = fields.Integer(string="Quality Checks", compute="_calc_lot_quality_counts")
    quality_alert_qty = fields.Integer(string="Quality Alerts", compute="_calc_lot_quality_counts")

    def _calc_lot_quality_counts(self):
        chk_model = self.env["quality.check"]
        alrt_model = self.env["quality.alert"]
        for lot in self:
            lot.quality_check_qty = chk_model.search_count([("lot_ids", "in", lot.ids)])
            lot.quality_alert_qty = alrt_model.search_count([("lot_ids", "in", lot.ids)])

    def action_lot_open_quality_checks(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Checks"),
            "res_model": "quality.check",
            "view_mode": "list,form",
            "domain": [("lot_ids", "in", [self.id])],
        }

    def action_lot_open_quality_alerts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Alerts"),
            "res_model": "quality.alert",
            "view_mode": "kanban,list,form",
            "domain": [("lot_ids", "in", [self.id])],
        }
