# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Payment token reference and IBAN display formatting for SEPA Direct Debit mandates."""

import re

from odoo import fields, models
from odoo.tools.bank_account_number import format_account_number


def _strip_iban_spaces(raw_text):
    return re.sub(r"\s+", "", raw_text or "").upper()


_SDD_MODE = "sepa_direct_debit"
_MANDATE_LINK_KW = {
    "domain": [("mandate_type", "=", "sepa")],
    "readonly": True,
    "ondelete": "set null",
}


class OnlineSepaToken(models.Model):
    _inherit = "payment.token"

    sdd_mandate_id = fields.Many2one(
        "account.direct.debit.mandate", "SEPA Direct Debit Mandate", **_MANDATE_LINK_KW
    )

    def _extract_raw_iban_label(self):
        self.ensure_one()
        bank_rec = self.sdd_mandate_id.partner_bank_id
        return (
            bank_rec.account_number
            if bank_rec
            else (self.payment_details or self.provider_ref or "")
        )

    def _build_display_name(self, *args, **kwargs):
        self.ensure_one()
        if self.provider_id.custom_mode != _SDD_MODE:
            return super()._build_display_name(*args, **kwargs)
        stripped = _strip_iban_spaces(self._extract_raw_iban_label())
        if not stripped:
            return super()._build_display_name(*args, **kwargs)
        limit = kwargs.get("max_length", 34)
        grouped = format_account_number(self.env, stripped)
        if not limit or len(grouped) <= limit:
            return grouped
        return f"{stripped[:2]}*{stripped[-4:]}" if len(stripped) >= 6 else stripped[:limit]
