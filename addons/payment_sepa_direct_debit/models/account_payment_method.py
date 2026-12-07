# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class AccountPaymentMethod(models.Model):
    _inherit = "account.payment.method"

    @api.model
    def _get_payment_method_information(self):
        info = super()._get_payment_method_information()
        info["sepa_direct_debit"] = {
            "mode": "unique",
            "type": ("bank",),
            "currency_ids": self.env.ref("base.EUR").ids,
        }
        return info

    @api.model
    def _get_sdd_payment_method_code(self):
        codes = super()._get_sdd_payment_method_code()
        if "sepa_direct_debit" not in codes:
            codes = [*codes, "sepa_direct_debit"]
        return codes

    @api.model
    def _get_mandate_type_per_code(self):
        mapping = super()._get_mandate_type_per_code()
        mapping["sepa_direct_debit"] = "sepa"
        return mapping
