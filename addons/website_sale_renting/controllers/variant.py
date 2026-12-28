# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields
from odoo.addons.website_sale.controllers.variant import WebsiteSaleVariantController
from odoo.http import request, route

from ..models.date_helpers import parse_rental_datetime


class WebsiteSaleRentingVariant(WebsiteSaleVariantController):
    @route()
    def get_combination_info_website(
        self, product_template_id, product_id, combination, add_qty, uom_id=None, **kwargs
    ):
        tz_name = self.env.website.tz or "UTC"
        start_dt = parse_rental_datetime(kwargs.get("start_date"), tz_name, is_end=False)
        end_dt = parse_rental_datetime(kwargs.get("end_date"), tz_name, is_end=True)
        if start_dt and end_dt:
            request.update_context(start_date=start_dt, end_date=end_dt)
        info = super().get_combination_info_website(
            product_template_id, product_id, combination, add_qty, uom_id=uom_id, **kwargs
        )
        for key in ("default_start_date", "default_end_date"):
            value = info.get(key)
            if value and not isinstance(value, str):
                if getattr(value, "tzinfo", None) is not None:
                    info[key] = value.isoformat(sep=" ")
                else:
                    info[key] = fields.Datetime.to_string(value)
        return info
