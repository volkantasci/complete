# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class MrpProductionBackorder(models.TransientModel):
    _inherit = "mrp.production.backorder"

    def _sf_finish_workorder(self, create_backorder):
        wo_id = self.env.context.get("sf_workorder_id")
        wo = self.env["mrp.workorder"].browse(int(wo_id)).exists()
        if not wo or wo.state in ("done", "cancel"):
            return {"type": "ir.actions.act_window_close"}

        mo = wo.production_id
        produced_qty = wo.qty_produced or mo.qty_producing or 0.0
        to_bo_ids = set(
            self.mrp_production_backorder_line_ids.filtered("to_backorder").mrp_production_id.ids
        )
        if (
            create_backorder
            and mo.id in to_bo_ids
            and produced_qty > 0
            and mo.uom_id.compare(produced_qty, mo.product_qty) < 0
        ):
            mo.qty_producing = produced_qty
            mo._split_productions({mo: [produced_qty, mo.product_qty - produced_qty]})

        wo.with_context(skip_backorder=True, mrp_display=True).do_finish()

        if (
            self.env.context.get("sf_close_mo")
            and mo.picking_type_auto_close
            and mo.state not in ("done", "cancel")
            and not mo.workorder_ids.filtered(lambda w: w.state not in ("done", "cancel"))
        ):
            if not mo.qty_producing:
                mo.qty_producing = wo.qty_produced or mo.product_qty
            mo.with_context(skip_backorder=True).button_mark_done()

        return {"type": "ir.actions.act_window_close"}

    def action_backorder(self):
        if self.env.context.get("sf_workorder_id"):
            return self._sf_finish_workorder(create_backorder=True)
        res = super().action_backorder()
        if self.env.context.get("mrp_display"):
            if isinstance(res, dict) and res.get("target") == "new":
                return res
            return {"type": "ir.actions.act_window_close"}
        return res

    def action_close_mo(self):
        if self.env.context.get("sf_workorder_id"):
            return self._sf_finish_workorder(create_backorder=False)
        res = super().action_close_mo()
        if self.env.context.get("mrp_display"):
            if isinstance(res, dict) and res.get("target") == "new":
                return res
            return {"type": "ir.actions.act_window_close"}
        return res
