# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models

SAFT_COUNTRY_CODES = {
    "AT",
    "BE",
    "BG",
    "HR",
    "CY",
    "CZ",
    "DK",
    "EE",
    "FI",
    "FR",
    "DE",
    "GR",
    "HU",
    "IE",
    "IT",
    "LV",
    "LT",
    "LU",
    "MT",
    "NL",
    "PL",
    "PT",
    "RO",
    "SK",
    "SI",
    "ES",
    "SE",
    "NO",
    "IS",
    "LI",
    "CH",
    "GB",
}


class ResCompany(models.Model):
    _inherit = "res.company"

    def account_saft_import_action(
        self,
    ):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "account_saft_import.open_saft_import_wizard"
        )
        action["context"] = {"default_company_id": self.id}
        return action

    def is_saft_import_available(self):
        self.ensure_one()
        country = self.account_fiscal_country_id or self.country_id
        return bool(country and country.code in SAFT_COUNTRY_CODES)
