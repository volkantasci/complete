# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Clear cached currency rates and fiscal years when fiscal years change."""

from odoo import models


class AccountFiscalYear(models.Model):
    _inherit = "account.fiscal.year"

    def _clear_fiscal_cache(self):
        self.env.cr.cache.pop("cached_fiscalyears_by_company", None)
        self.env.cr.cache.pop("res_currency_to_company_rates", None)

    def create(self, vals_list):
        records = super().create(vals_list)
        records._clear_fiscal_cache()
        return records

    def write(self, vals):
        result = super().write(vals)
        self._clear_fiscal_cache()
        return result

    def unlink(self):
        result = super().unlink()
        self._clear_fiscal_cache()
        return result
