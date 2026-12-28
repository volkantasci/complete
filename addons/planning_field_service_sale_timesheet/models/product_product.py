# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class FieldServiceCatalogProduct(models.Model):
    _inherit = "product.product"

    fsm_quantity = fields.Float(
        string="Intervention Quantity",
        compute="_compute_fsm_quantity",
        inverse="_inverse_fsm_quantity",
        search="_search_fsm_quantity",
    )

    def _field_service_slot(self):
        slot_id = (
            self.env.context.get("intervention_id")
            or self.env.context.get("fsm_intervention_id")
            or self.env.context.get("default_intervention_id")
        )
        if not slot_id:
            return self.env["planning.slot"]
        return self.env["planning.slot"].browse(int(slot_id)).exists()

    @api.depends_context("intervention_id", "fsm_intervention_id", "default_intervention_id")
    def _compute_fsm_quantity(self):  # catalog quantity
        slot = self._field_service_slot()
        lines = slot._get_fsm_material_lines(self.ids) if slot else self.env["sale.order.line"]
        qty_by_product = {}
        for line in lines:
            qty_by_product[line.product_id.id] = (
                qty_by_product.get(line.product_id.id, 0.0) + line.product_uom_qty
            )
        if slot and hasattr(slot, "_get_fsm_catalog_quantity"):
            for product in self:
                qty_by_product[product.id] = slot._get_fsm_catalog_quantity(product)
        for product in self:
            product.fsm_quantity = qty_by_product.get(product.id, 0.0)

    def _inverse_fsm_quantity(self):  # write quantity to slot
        slot = self._field_service_slot()
        if not slot:
            return
        for product in self:
            slot._update_fsm_catalog_quantity(product, product.fsm_quantity)

    def _search_fsm_quantity(self, operator, value):  # search by catalog
        slot = self._field_service_slot()
        if not slot:
            return [("id", "=", 0)]
        lines = slot._get_fsm_material_lines()
        ids = [line.product_id.id for line in lines]
        if operator in ("=", "in") and not value:
            return [("id", "not in", ids)]
        return [("id", "in", ids)]

    def _get_fsm_action_slot(self):
        slot = self._field_service_slot()
        if slot:
            return slot
        if self.env.context.get("active_model") == "planning.slot":
            return self.env["planning.slot"].browse(self.env.context.get("active_id"))
        return self.env["planning.slot"]

    def set_fsm_quantity(self, quantity):  # set catalog qty
        slot = self._get_fsm_action_slot()
        if not slot:
            return False
        for product in self:
            slot._update_fsm_catalog_quantity(product, max(0.0, quantity or 0.0))
        return True

    def fsm_add_quantity(self):
        self.ensure_one()
        slot = self._get_fsm_action_slot()
        if not slot:
            return False
        slot._update_fsm_catalog_quantity(self, self.fsm_quantity + 1.0)
        return True

    def fsm_remove_quantity(self):  # decrement catalog qty
        self.ensure_one()
        slot = self._get_fsm_action_slot()
        if not slot:
            return False
        slot._update_fsm_catalog_quantity(self, max(0.0, self.fsm_quantity - 1.0))
        return True

    def action_assign_serial(self):
        self.ensure_one()
        slot = self._get_fsm_action_slot()
        if slot and "field.service.stock.tracking" in self.env:
            return slot._open_stock_tracking_wizard(self)
        return {
            "type": "ir.actions.act_window",
            "name": _("Lots / Serial Numbers"),
            "res_model": "stock.lot",
            "view_mode": "list,form",
            "domain": [("product_id", "=", self.id)],  # lots of this product
        }

    def action_product_forecast_report(self):
        self.ensure_one()
        slot = self._get_fsm_action_slot()
        if slot and "field.service.stock.tracking" in self.env:
            return slot._open_stock_tracking_wizard(self)
        return super().action_product_forecast_report()
