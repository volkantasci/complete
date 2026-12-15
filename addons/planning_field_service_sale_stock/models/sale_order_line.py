# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class FieldServiceStockSaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    fsm_lot_id = fields.Many2one(
        "stock.lot",
        string="Serial/Lot Number",
        check_company=True,
        index="btree_not_null",
    )

    @api.constrains("fsm_lot_id", "product_id")
    def _check_fsm_lot_product(self):
        for line in self:
            if line.fsm_lot_id and line.fsm_lot_id.product_id != line.product_id:
                raise ValidationError(
                    _(
                        "Serial/Lot number %(lot)s does not belong to product %(product)s.",
                        lot=line.fsm_lot_id.name,
                        product=line.product_id.display_name,
                    )
                )

    def _prepare_procurement_values(self):
        values = super()._prepare_procurement_values()
        slot = self.planning_slot_id if "planning_slot_id" in self._fields else False
        if slot:
            users = slot.resource_ids.mapped("user_id")
            if users:
                wh = users[:1].with_company(slot.company_id)._get_default_warehouse_id()
                if wh:
                    values["warehouse_id"] = wh
                    values["company_id"] = wh.company_id or slot.company_id
        if self.fsm_lot_id:
            values["restrict_lot_id"] = self.fsm_lot_id.id
        return values

    def _action_launch_stock_rule(self, *, previous_product_uom_qty=False):
        res = super()._action_launch_stock_rule(previous_product_uom_qty=previous_product_uom_qty)
        for line in self:
            if line.fsm_lot_id and line.move_ids:
                moves = line.move_ids.filtered(lambda m: m.state not in ("done", "cancel"))
                for move in moves:
                    if not move.lot_ids:
                        move.lot_ids = [(6, 0, line.fsm_lot_id.ids)]
        return res

    def _get_product_catalog_lines_data(self, *args, **kwargs):
        data = super()._get_product_catalog_lines_data(*args, **kwargs)
        data["fsmLot"] = self.fsm_lot_id.name if self.fsm_lot_id else False
        data["tracking"] = self.product_id.tracking or False
        return data
