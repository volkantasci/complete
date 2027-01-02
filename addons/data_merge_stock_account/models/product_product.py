# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ProductProductDataMerge(models.Model):
    _inherit = "product.product"

    def _merge_method(self, destination, sources):
        """Generic product merge with valuation sync; return the engine's expected outcome dict."""
        outcome = {}
        if hasattr(super(), "_merge_method"):
            outcome = super()._merge_method(destination, sources)
        if destination and sources and hasattr(destination, "_correct_inventory_valuation"):
            closing_date = self.env.company._get_last_closing_date()
            destination.sudo()._correct_inventory_valuation(closing_date)
        if not isinstance(outcome, dict):
            outcome = {}
        outcome.setdefault("log_chatter", True)
        outcome.setdefault("post_merge", True)
        return outcome

