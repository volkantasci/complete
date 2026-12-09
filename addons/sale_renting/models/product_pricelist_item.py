# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import models

from .periodicity import coerce_datetime, count_billing_periods


class RentingProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    def _rental_multiplier(self, product, kwargs: dict) -> int | None:
        if kwargs.get("depth", 0) != 0:
            return None
        unit = getattr(product, "rent_periodicity", False)
        if not unit:
            return None
        start_dt = coerce_datetime(kwargs.get("start_date", self.env.context.get("start_date")))
        end_dt = coerce_datetime(kwargs.get("end_date", self.env.context.get("end_date")))
        if not start_dt or not end_dt or start_dt >= end_dt:
            return None
        return count_billing_periods(unit, start_dt, end_dt)

    def _compute_price(self, product, quantity, uom, **kwargs) -> float:
        unit_price = super()._compute_price(product, quantity, uom, **kwargs)
        factor = self._rental_multiplier(product, kwargs)
        return unit_price * factor if factor is not None else unit_price

    def _compute_price_before_discount(self, product, quantity, uom, **kwargs) -> float:
        base_unit = super()._compute_price_before_discount(product, quantity, uom, **kwargs)
        factor = self._rental_multiplier(product, kwargs)
        return base_unit * factor if factor is not None else base_unit
