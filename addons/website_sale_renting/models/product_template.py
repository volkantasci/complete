# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import models
from odoo.addons.sale_renting.models.periodicity import PERIOD_SECONDS, coerce_datetime
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools.date_utils import localized

from .date_helpers import active_request_cart, localized_clock_float


class ProductTemplateWebsiteRenting(models.Model):
    _inherit = "product.template"

    def _get_default_end_delta(self) -> timedelta:
        delta = super()._get_default_end_delta()
        unit_seconds = PERIOD_SECONDS.get(self.rent_periodicity)
        if unit_seconds and self.minimum_quantity and self.minimum_quantity > 1:
            delta += timedelta(seconds=unit_seconds * (self.minimum_quantity - 1))
        return delta

    def _is_purchasable(self, product=None) -> bool:
        allowed = super()._is_purchasable(product=product)
        if not allowed or not self.rent_periodicity:
            return allowed
        if self.rent_periodicity == "hours":
            return True
        cart = active_request_cart(self.env)
        if not cart or not cart.is_rental_order:
            return True
        rented_lines = cart.order_line.filtered(lambda ln: ln.is_rental and not ln.display_type)
        if not rented_lines or rented_lines.product_id.product_tmpl_id == self:
            return True
        tz_name = cart.website_id.tz or self.env.website.tz or "UTC"
        cart_pickup = localized_clock_float(cart.rental_start_date, tz_name)
        cart_return = localized_clock_float(cart.rental_return_date, tz_name)
        return (
            round(self.pickup_time or 0.0, 2) == cart_pickup
            and round(self.return_time or 0.0, 2) == cart_return
        )

    def _get_additional_combination_info(
        self, product_or_template, quantity, uom, website, pricelist, fiscal_position, **kwargs
    ):
        if not self.rent_periodicity:
            return super()._get_additional_combination_info(
                product_or_template, quantity, uom, website, pricelist, fiscal_position, **kwargs
            )
        cart = active_request_cart(self.env).with_context(self.env.context)
        start_dt, end_dt = cart._get_default_rental_dates(
            self,
            start_date=kwargs.get("start_date"),
            end_date=kwargs.get("end_date"),
            website=website,
        )
        if start_dt and end_dt and end_dt <= start_dt:
            raise UserError(
                self.env._("Return date and time must occur after pickup date and time.")
            )
        scoped_self = self.with_context(start_date=start_dt, end_date=end_dt)
        scoped_target = product_or_template.with_context(start_date=start_dt, end_date=end_dt)
        info = super(ProductTemplateWebsiteRenting, scoped_self)._get_additional_combination_info(
            scoped_target, quantity, uom, website, pricelist, fiscal_position, **kwargs
        )
        info.pop("minimum_qty", None)
        info.pop("minimum_qty_reached_message", None)
        info.pop("base_unit_price", None)
        info.pop("base_unit_name", None)
        if self.minimum_quantity and self.minimum_quantity > 1:
            info["minimum_rental_qty"] = self.minimum_quantity
        period_count = self._get_number_of_periods(start_dt, end_dt) or 1
        info.update(
            {
                "is_rental": True,
                "rent_periodicity": self.rent_periodicity,
                "rental_duration": period_count,
                "rental_unit": self._get_rent_periodicity_label(plural=period_count != 1),
                "default_start_date": localized(start_dt),
                "default_end_date": localized(end_dt),
            }
        )
        return info

    def _get_price_before_discount(
        self, pricelist_item, pricelist_price, product_or_template, quantity, uom, currency
    ):
        if self.rent_periodicity:
            active_pl = pricelist_item.pricelist_id or (
                request.pricelist if request and getattr(request, "pricelist", None) else None
            )
            if active_pl:
                return active_pl._get_product_price(
                    product_or_template, quantity or 1.0, uom=uom, currency=currency
                )
            return pricelist_price
        return super()._get_price_before_discount(
            pricelist_item, pricelist_price, product_or_template, quantity, uom, currency
        )

    def _search_render_results_prices(self, mapping, combination_info):
        if combination_info.get("is_rental") and not combination_info.get("hide_price"):
            currency = mapping["search_item_metadata"]["display_currency"]
            return self.env["ir.ui.view"]._render_template(
                "website_sale_renting.rental_search_result_price",
                {
                    "combination_info": combination_info,
                    "currency": currency,
                },
            )
        return super()._search_render_results_prices(mapping, combination_info)

    def _get_sales_prices(self, pricelist_sudo, fiscal_position_sudo, website):
        prices = super()._get_sales_prices(pricelist_sudo, fiscal_position_sudo, website)
        start_dt = coerce_datetime(self.env.context.get("start_date"))
        end_dt = coerce_datetime(self.env.context.get("end_date"))
        has_span = bool(start_dt and end_dt and end_dt > start_dt)
        for tmpl in self.filtered("rent_periodicity"):
            entry = prices.get(tmpl.id)
            if entry is None:
                continue
            span_count = (tmpl._get_number_of_periods(start_dt, end_dt) or 1) if has_span else 1
            entry.pop("base_unit_price", None)
            entry.update(
                {
                    "is_rental": True,
                    "rental_duration": span_count,
                    "rental_unit": tmpl._get_rent_periodicity_label(plural=span_count != 1),
                }
            )
        return prices

    def _search_get_detail(self, website, order, options):
        detail = super()._search_get_detail(website, order, options)
        if options.get("rent_only") or (options.get("from_date") and options.get("to_date")):
            detail["base_domain"].append([("rent_periodicity", "!=", False)])
        return detail
