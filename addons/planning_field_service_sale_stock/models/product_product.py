# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class FieldServiceTrackedProduct(models.Model):
    _inherit = "product.product"

    serial_missing = fields.Boolean(string="Serial Missing", compute="_compute_serial_missing")
    quantity_decreasable = fields.Boolean(
        string="Quantity Decreasable", compute="_compute_quantity_decreasable"
    )
    quantity_decreasable_sum = fields.Integer(
        string="Decreasable Count", compute="_compute_quantity_decreasable"
    )

    def _compute_serial_missing(self):  # serial check
        for product in self:
            slot = (
                product._field_service_slot()
                if hasattr(product, "_field_service_slot")
                else self.env["planning.slot"]
            )
            if (
                slot
                and product.tracking in ("serial", "lot")
                and hasattr(slot, "_get_fsm_material_lines")
            ):
                lines = slot._get_fsm_material_lines([product.id])
                product.serial_missing = bool(lines) and not any(line.fsm_lot_id for line in lines)
            else:
                product.serial_missing = False  # nothing missing

    def _compute_quantity_decreasable(self):  # decreasable quantity
        for product in self:
            product.quantity_decreasable = True
            product.quantity_decreasable_sum = 0

    def action_assign_serial(self, from_onchange=False):  # open tracking wizard
        self.ensure_one()
        slot = (
            self._get_fsm_action_slot()
            if hasattr(self, "_get_fsm_action_slot")
            else self.env["planning.slot"]
        )
        if not slot:
            return False
        return slot._open_stock_tracking_wizard(self, from_onchange=from_onchange)

    def action_product_forecast_report(self):
        return super().action_product_forecast_report()

    def _fsm_target_warehouse(self):
        self.ensure_one()
        slot = (
            self._get_fsm_action_slot()
            if hasattr(self, "_get_fsm_action_slot")
            else self.env["planning.slot"]
        )
        if slot:
            users = slot.resource_ids.mapped("user_id")
            if users:
                return users[:1].with_company(slot.company_id)._get_default_warehouse_id()
        return self.env["stock.warehouse"]
