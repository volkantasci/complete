# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.product.controllers.catalog import ProductCatalogController
from odoo.http import request, route


class CatalogControllerFieldService(ProductCatalogController):  # fsm catalog route
    def _get_fsm_slot(self, order_id):
        if not order_id:
            return request.env["planning.slot"]
        return request.env["planning.slot"].browse(int(order_id)).exists()

    def _build_fsm_order_summary(self, slot):
        order = slot._get_fsm_sale_order() if slot else request.env["sale.order"]
        currency = (
            order.currency_id
            if order
            else (slot.currency_id or request.env.company.currency_id)
        )
        lines = []
        total = 0.0
        if slot:
            for line in slot._get_fsm_material_lines():
                lines.append(
                    {
                        "id": line.id,
                        "product_id": line.product_id.id,
                        "name": line.product_id.display_name or line.name,
                        "quantity": line.product_uom_qty,
                        "subtotal": line.price_subtotal,
                    }
                )
                total += line.price_subtotal
        return {
            "order_name": order.name if order else slot.display_name,
            "currency_symbol": currency.symbol or "$",
            "currency_position": currency.position or "before",
            "amount_total": round(total, 2),
            "lines": lines,
        }

    @route("/product/catalog/fsm_order_summary", auth="user", type="jsonrpc")
    def product_catalog_fsm_order_summary(self, order_id, **kwargs):
        slot = self._get_fsm_slot(kwargs.get("intervention_id") or order_id)
        if not slot:
            return {
                "order_name": "",
                "currency_symbol": "$",
                "currency_position": "before",
                "amount_total": 0.0,
                "lines": [],
            }
        return self._build_fsm_order_summary(slot)

    @route("/product/catalog/fsm_add_section", auth="user", type="jsonrpc")
    def product_catalog_fsm_add_section(self, order_id, name="New Section", **kwargs):
        slot = self._get_fsm_slot(kwargs.get("intervention_id") or order_id)
        if not slot:
            return {"ok": False}
        order = slot._ensure_fsm_sale_order()
        if order:
            request.env["sale.order.line"].sudo().create(
                {
                    "order_id": order.id,
                    "display_type": "line_section",
                    "name": name or "New Section",
                    "planning_slot_id": slot.id,
                }
            )
        return self._build_fsm_order_summary(slot)

    @route()
    def product_catalog_get_order_lines_info(self, res_model, order_id, product_ids, **kwargs):
        if res_model == "planning.slot" or kwargs.get("intervention_id"):
            slot = self._get_fsm_slot(kwargs.get("intervention_id") or order_id)
            if not slot:
                return {}
            products = request.env["product.product"].browse(product_ids)
            result = {}
            slot_ctx = slot.with_context(intervention_id=slot.id)
            for product in products:
                price = 0.0
                if slot.pricelist_id:
                    price = slot.pricelist_id._get_product_price(
                        product, 1.0, currency=slot.currency_id
                    )
                else:
                    price = product.list_price
                lines = slot_ctx._get_fsm_catalog_lines([product.id])
                result[product.id] = {
                    "price": price,
                    "quantity": slot._get_fsm_catalog_quantity(product),
                    "subtotal": sum(lines.mapped("price_subtotal")),
                    "uomId": product.uom_id.id,
                    "uomDisplayName": product.uom_id.name,
                    "productType": product.type,
                    "tracking": product.tracking or "none",
                    "readOnly": slot.state not in ("2_published", "3_in_progress", "4_completed")
                    and not request.env.user.has_group("planning.group_planning_manager"),
                    "warning": product.sale_line_warn_msg or False,
                }
            return result
        return super().product_catalog_get_order_lines_info(
            res_model, order_id, product_ids, **kwargs
        )

    @route()
    def product_catalog_update_order_line_info(
        self, res_model, order_id, product_id, quantity=0, uom_id=False, **kwargs
    ):
        if res_model == "planning.slot" or kwargs.get("intervention_id"):
            slot = self._get_fsm_slot(kwargs.get("intervention_id") or order_id)
            if not slot:
                return {}
            product = request.env["product.product"].browse(int(product_id))
            price = (
                slot.pricelist_id._get_product_price(product, 1.0, currency=slot.currency_id)
                if slot.pricelist_id
                else product.list_price
            )
            if (
                product.tracking in ("lot", "serial")
                and float(quantity or 0) > 0
                and hasattr(slot, "_open_stock_tracking_wizard")
            ):
                wizard = slot._open_stock_tracking_wizard(product)
                lines = slot._get_fsm_catalog_lines([product.id])
                return {
                    "price": price,
                    "quantity": sum(lines.mapped("product_uom_qty")),
                    "subtotal": sum(lines.mapped("price_subtotal")),
                    "wizard": wizard,
                }
            res = slot._update_fsm_catalog_quantity(product, quantity)
            res["price"] = price
            return res
        return super().product_catalog_update_order_line_info(
            res_model, order_id, product_id, quantity=quantity, uom_id=uom_id, **kwargs
        )
