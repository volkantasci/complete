# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.addons.sale.controllers.combo_configurator import SaleComboConfiguratorController
from odoo.addons.sale.controllers.product_configurator import SaleProductConfiguratorController
from odoo.http import route

from ..models.periodicity import coerce_datetime


def _decode_rental_bounds(params: dict) -> dict:
    updated = dict(params)
    for key in ("start_date", "end_date"):
        if updated.get(key):
            updated[key] = coerce_datetime(updated[key])
    return updated


class RentingProductConfiguratorController(SaleProductConfiguratorController):
    @route(
        route="/sale/product_configurator/get_values",
        type="jsonrpc",
        auth="user",
        readonly=True,
    )
    def sale_product_configurator_get_values(
        self,
        product_template_id,
        quantity,
        so_date,
        currency_id=None,
        product_uom_id=None,
        company_id=None,
        pricelist_id=None,
        ptav_ids=None,
        only_main_product=False,
        show_price=True,
        **kwargs,
    ):
        return super().sale_product_configurator_get_values(
            product_template_id,
            quantity,
            so_date,
            currency_id=currency_id,
            product_uom_id=product_uom_id,
            company_id=company_id,
            pricelist_id=pricelist_id,
            ptav_ids=ptav_ids,
            only_main_product=only_main_product,
            show_price=show_price,
            **_decode_rental_bounds(kwargs),
        )


class RentingComboConfiguratorController(SaleComboConfiguratorController):
    @route(
        route="/sale/combo_configurator/get_data",
        type="jsonrpc",
        auth="user",
        readonly=True,
    )
    def sale_combo_configurator_get_data(
        self,
        product_tmpl_id,
        quantity,
        date,
        currency_id=None,
        company_id=None,
        pricelist_id=None,
        selected_combo_items=None,
        **kwargs,
    ):
        return super().sale_combo_configurator_get_data(
            product_tmpl_id,
            quantity,
            date,
            currency_id=currency_id,
            company_id=company_id,
            pricelist_id=pricelist_id,
            selected_combo_items=selected_combo_items,
            **_decode_rental_bounds(kwargs),
        )

    @route(
        route="/sale/combo_configurator/get_price",
        type="jsonrpc",
        auth="user",
        readonly=True,
    )
    def sale_combo_configurator_get_price(
        self,
        product_tmpl_id,
        quantity,
        date,
        currency_id=None,
        company_id=None,
        pricelist_id=None,
        **kwargs,
    ):
        return super().sale_combo_configurator_get_price(
            product_tmpl_id,
            quantity,
            date,
            currency_id=currency_id,
            company_id=company_id,
            pricelist_id=pricelist_id,
            **_decode_rental_bounds(kwargs),
        )
