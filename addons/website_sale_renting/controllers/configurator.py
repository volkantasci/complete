# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.website_sale.controllers.combo_configurator import (
    WebsiteSaleComboConfiguratorController,
)
from odoo.addons.website_sale.controllers.product_configurator import (
    WebsiteSaleProductConfiguratorController,
)
from odoo.http import route

from ..models.date_helpers import parse_rental_datetime


def _normalize_window_kwargs(params: dict, tz_name: str) -> dict:
    cleaned = dict(params)
    if cleaned.get("start_date"):
        cleaned["start_date"] = parse_rental_datetime(cleaned["start_date"], tz_name, is_end=False)
    if cleaned.get("end_date"):
        cleaned["end_date"] = parse_rental_datetime(cleaned["end_date"], tz_name, is_end=True)
    return cleaned


class WebsiteSaleRentingProductConfigurator(WebsiteSaleProductConfiguratorController):
    @route()
    def website_sale_product_configurator_get_values(self, *args, **kwargs):
        tz_name = self.env.website.tz or "UTC"
        return super().website_sale_product_configurator_get_values(
            *args, **_normalize_window_kwargs(kwargs, tz_name)
        )

    @route()
    def website_sale_product_configurator_update_combination(self, *args, **kwargs):
        tz_name = self.env.website.tz or "UTC"
        return super().website_sale_product_configurator_update_combination(
            *args, **_normalize_window_kwargs(kwargs, tz_name)
        )

    @route()
    def website_sale_product_configurator_get_optional_products(self, *args, **kwargs):
        tz_name = self.env.website.tz or "UTC"
        return super().website_sale_product_configurator_get_optional_products(
            *args, **_normalize_window_kwargs(kwargs, tz_name)
        )


class WebsiteSaleRentingComboConfigurator(WebsiteSaleComboConfiguratorController):
    @route()
    def website_sale_combo_configurator_get_data(self, *args, **kwargs):
        tz_name = self.env.website.tz or "UTC"
        return super().website_sale_combo_configurator_get_data(
            *args, **_normalize_window_kwargs(kwargs, tz_name)
        )

    @route()
    def website_sale_combo_configurator_get_price(self, *args, **kwargs):
        tz_name = self.env.website.tz or "UTC"
        return super().website_sale_combo_configurator_get_price(
            *args, **_normalize_window_kwargs(kwargs, tz_name)
        )
