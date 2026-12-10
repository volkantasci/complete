# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields
from odoo.addons.website_sale.controllers.cart import Cart
from odoo.http import request, route

from ..models.date_helpers import parse_rental_datetime


class WebsiteSaleRentingCart(Cart):
    @route()
    def add_to_cart(
        self,
        product_template_id,
        product_id,
        quantity,
        uom_id=None,
        product_custom_attribute_values=None,
        no_variant_attribute_value_ids=None,
        linked_products=None,
        **kwargs,
    ):
        tz_name = self.env.website.tz or "UTC"
        if kwargs.get("start_date"):
            kwargs["start_date"] = parse_rental_datetime(
                kwargs["start_date"], tz_name, is_end=False
            )
        if kwargs.get("end_date"):
            kwargs["end_date"] = parse_rental_datetime(kwargs["end_date"], tz_name, is_end=True)
        return super().add_to_cart(
            product_template_id,
            product_id,
            quantity,
            uom_id=uom_id,
            product_custom_attribute_values=product_custom_attribute_values,
            no_variant_attribute_value_ids=no_variant_attribute_value_ids,
            linked_products=linked_products,
            **kwargs,
        )

    @route(
        route="/shop/cart/update_renting",
        type="jsonrpc",
        auth="public",
        methods=["POST"],
        website=True,
    )
    def cart_update_renting(self, start_date=None, end_date=None, **_kwargs):
        order_sudo = request.cart
        if not order_sudo:
            return {
                "start_date": False,
                "end_date": False,
                "warning": self.env._("Your cart currently has no items to reschedule."),
                "values": {},
            }
        order_sudo._check_not_partially_paid()
        warning = order_sudo._cart_update_renting_period(start_date, end_date)
        refreshed = self._get_updated_cart_page_values(order_sudo) if not warning else {}
        return {
            "start_date": (
                fields.Datetime.to_string(order_sudo.rental_start_date)
                if order_sudo.rental_start_date
                else False
            ),
            "end_date": (
                fields.Datetime.to_string(order_sudo.rental_return_date)
                if order_sudo.rental_return_date
                else False
            ),
            "warning": warning,
            "values": refreshed,
        }
