# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models


def _barcode_warning(message):
    return {
        "type": "ir.actions.client",
        "tag": "display_notification",
        "params": {
            "type": "warning",
            "message": message,
            "sticky": False,
        },
    }


class FieldServiceBarcodeSlot(models.Model):
    _inherit = "planning.slot"

    @api.model
    def action_fsm_add_product_from_barcode(self, barcode):  # resolves product or packaging
        self.ensure_one()
        code = (barcode or "").strip()
        if not code:
            return _barcode_warning(_("No barcode was provided."))
        Product = self.env["product.product"].sudo()
        domain = self._get_available_product_materials_domain()
        product = Product.search(domain + [("barcode", "=", code)], limit=1)
        added_qty = 1.0
        if not product:
            packaging = self.env["product.uom"].sudo().search([("barcode", "=", code)], limit=1)
            if packaging and packaging.product_id:
                candidate = packaging.product_id
                if candidate.search_count(domain + [("id", "=", candidate.id)]):
                    product = candidate
                    added_qty = packaging.uom_id.factor / (product.uom_id.factor or 1.0)
        if not product:
            return _barcode_warning(_("No product matches barcode %s.", code))
        editable = self.state in (
            "2_published",
            "3_in_progress",
            "4_completed",
        ) or self.env.user.has_group("planning.group_planning_manager")
        if not editable:
            return _barcode_warning(
                _(
                    "Product %s cannot be modified in the catalog for this intervention.",
                    product.display_name,
                )
            )
        if bool(product.tracking):
            wizard = (
                self._open_stock_tracking_wizard(product)
                if hasattr(self, "_open_stock_tracking_wizard")
                else False
            )
            if wizard:
                return wizard
        old_qty = sum(self._get_fsm_material_lines([product.id]).mapped("product_uom_qty"))
        res = self._update_fsm_catalog_quantity(product, old_qty + added_qty)
        res["product_id"] = product.id
        res["added_quantity"] = added_qty
        return res
