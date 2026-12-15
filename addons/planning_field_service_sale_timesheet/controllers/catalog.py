# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.product.controllers.catalog import ProductCatalogController
from odoo.http import request, route


class CatalogControllerFieldService(ProductCatalogController):  # fsm catalog route
    def _get_fsm_slot(self, order_id):
        if not order_id:
            return request.env["planning.slot"]
        return request.env["planning.slot"].browse(int(order_id)).exists()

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
                    "quantity": sum(lines.mapped("product_uom_qty")),
                    "subtotal": sum(lines.mapped("price_subtotal")),
                    "uomId": product.uom_id.id,
                    "uomDisplayName": product.uom_id.name,
                    "productType": product.type,
                    "readOnly": slot.state not in ("2_published", "3_in_progress", "4_completed")
                    and not request.env.user.has_group("planning.group_planning_manager"),
                    "warning": product.sale_line_warn_msg or False,
                }
            return result
        return super().product_catalog_get_order_lines_info(res_model, order_id,
            product_ids, **kwargs)

    @route()
    def product_catalog_update_order_line_info(
        self, res_model, order_id, product_id, quantity=0, uom_id=False, **kwargs
    ):
        if res_model == "planning.slot" or kwargs.get("intervention_id"):
            slot = self._get_fsm_slot(kwargs.get("intervention_id") or order_id)
            if not slot:
                return {}
            product = request.env["product.product"].browse(int(product_id))
            res = slot._update_fsm_catalog_quantity(product, quantity)
            res["price"] = 0.0
            if slot.pricelist_id:
                res["price"] = slot.pricelist_id._get_product_price(
                    product, 1.0, currency=slot.currency_id
                )
            else:
                res["price"] = product.list_price
            if bool(product.tracking) and quantity > 0:
                res["wizard"] = (
                    slot._open_stock_tracking_wizard(product)
                    if hasattr(slot, "_open_stock_tracking_wizard")
                    else False
                )
            return res
        return super().product_catalog_update_order_line_info(res_model, order_id,
            product_id, quantity=quantity, uom_id=uom_id, **kwargs)
