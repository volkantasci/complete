# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import fields, models
from odoo.tools.bank_account_number import format_account_number


class PaymentToken(models.Model):
    _inherit = "payment.token"

    sdd_mandate_id = fields.Many2one(
        comodel_name="account.direct.debit.mandate",
        string="SEPA Direct Debit Mandate",
        domain="[('mandate_type', '=', 'sepa')]",
        readonly=True,
        ondelete="set null",
    )

    def _build_display_name(self, *_args, max_length=34, should_pad=True, **_kwargs):
        self.ensure_one()
        if self.provider_id.custom_mode != "sepa_direct_debit":
            return super()._build_display_name(
                *_args, max_length=max_length, should_pad=should_pad, **_kwargs
            )
        raw = (
            self.sdd_mandate_id.partner_bank_id.account_number
            if self.sdd_mandate_id and self.sdd_mandate_id.partner_bank_id
            else (self.payment_details or self.provider_ref or "")
        )
        compact = re.sub(r"\s+", "", raw).upper()
        if not compact:
            return super()._build_display_name(
                *_args, max_length=max_length, should_pad=should_pad, **_kwargs
            )
        formatted = format_account_number(self.env, compact)
        if not max_length or len(formatted) <= max_length:
            return formatted
        if len(compact) >= 6:
            return f"{compact[:2]}*{compact[-4:]}"
        return compact[:max_length]
