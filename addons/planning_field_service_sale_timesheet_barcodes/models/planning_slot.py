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
    def action_fsm_add_product_from_barcode(self, barcode, section_id=None):  # barcode scan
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
        order = self._get_fsm_sale_order() if hasattr(self, "_get_fsm_sale_order") else False
        if order and order.locked:
            return _barcode_warning(
                _(
                    "Product %s cannot be modified in the catalog for a locked order.",
                    product.display_name,
                )
            )
        if bool(getattr(product, "tracking", False)):
            wizard = (
                self._open_stock_tracking_wizard(product)
                if hasattr(self, "_open_stock_tracking_wizard")
                else False
            )
            if wizard:
                return wizard
        if order and section_id:
            return self._scan_into_section(product, added_qty, int(section_id))
        if order:
            return self._scan_outside_sections(product, added_qty)
        old_qty = sum(self._get_fsm_material_lines([product.id]).mapped("product_uom_qty"))
        res = self._update_fsm_catalog_quantity(product, old_qty + added_qty)
        res["product_id"] = product.id
        res["added_quantity"] = added_qty
        return res

    def _scan_outside_sections(self, product, added_qty):  # scan without active section
        self.ensure_one()
        order = self._get_fsm_sale_order()
        outside = self._get_outside_section_lines(order).filtered(
            lambda line: line.product_id == product
        )
        if outside:
            current = outside[0]
            res = self._update_fsm_catalog_quantity(
                product, current.product_uom_qty + added_qty, line=current
            )
            res["product_id"] = product.id
            res["added_quantity"] = added_qty
            res["line_id"] = current.id
            return res
        lines = self.env["sale.order.line"].sudo().create(
            {
                "order_id": order.id,
                "product_id": product.id,
                "product_uom_qty": added_qty,
                "planning_slot_id": self.id,
            }
        )
        lines._compute_name()
        if lines._should_reset_under_warranty():
            lines.price_unit = 0.0
        return {
            "product_id": product.id,
            "added_quantity": added_qty,
            "quantity": added_qty,
            "subtotal": lines.price_subtotal,
            "line_id": lines.id,
        }

    def _get_outside_section_lines(self, order):  # lines before any section
        self.ensure_one()
        result = self.env["sale.order.line"]
        for line in order.order_line:
            if line.display_type in ("line_section", "line_subsection"):
                break
            if not line.display_type:
                result |= line
        return result

    def _scan_into_section(self, product, added_qty, section_id):  # section-aware scan
        self.ensure_one()
        order = self._get_fsm_sale_order()
        if not order:
            return _barcode_warning(_("Add the product to the intervention before scanning."))
        section = order.order_line.filtered(lambda line: line.id == section_id)
        section_lines = self._get_section_material_lines(order, section)
        current = section_lines.filtered(lambda line: line.product_id == product)[:1]
        if current:
            res = self._update_fsm_catalog_quantity(
                product, current.product_uom_qty + added_qty, line=current
            )
            res["product_id"] = product.id
            res["added_quantity"] = added_qty
            res["line_id"] = current.id
            return res
        lines = self.env["sale.order.line"].sudo().create(
            {
                "order_id": order.id,
                "product_id": product.id,
                "product_uom_qty": added_qty,
                "planning_slot_id": self.id,
                "sequence": (
                    max(section_lines.mapped("sequence") or [section.sequence]) + 1
                    if section
                    else 10
                ),
            }
        )
        lines._compute_name()
        if lines._should_reset_under_warranty():
            lines.price_unit = 0.0
        return {
            "product_id": product.id,
            "added_quantity": added_qty,
            "quantity": added_qty,
            "subtotal": lines.price_subtotal,
            "line_id": lines.id,
        }

    def _get_section_material_lines(self, order, section):  # lines inside a section
        self.ensure_one()
        if not section:
            return order.order_line.filtered(lambda line: not line.display_type)
        result = self.env["sale.order.line"]
        in_section = False
        for line in order.order_line:
            if line == section:
                in_section = True
                continue
            if line.display_type in ("line_section", "line_subsection"):
                if in_section:
                    break
                continue
            if in_section:
                result |= line
        return result
