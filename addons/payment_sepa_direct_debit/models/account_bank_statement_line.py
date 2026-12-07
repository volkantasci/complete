# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import api, models
from odoo.addons.payment_custom import const as custom_const
from odoo.tools.float_utils import float_compare


def _clean_iban_str(value):
    return re.sub(r"\s+", "", (value or "")).upper()


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        cron = self.env.ref(
            "payment_sepa_direct_debit.cron_auto_confirm_paid_sepa_txs",
            raise_if_not_found=False,
        )
        if cron:
            cron.sudo()._trigger()
        return lines

    @api.model
    def _cron_confirm_sepa_transactions(self):
        """Match pending online SEPA transactions against EUR bank statement lines."""
        eur = self.env.ref("base.EUR", raise_if_not_found=False)
        if not eur:
            return 0
        pending_txs = (
            self.env["payment.transaction"]
            .sudo()
            .search(
                [
                    ("state", "=", "pending"),
                    ("provider_id.code", "=", "custom"),
                    ("provider_id.custom_mode", "=", "sepa_direct_debit"),
                    ("currency_id", "=", eur.id),
                ]
            )
        )
        if not pending_txs:
            return 0

        confirmed_count = 0
        for tx in pending_txs:
            ref = (tx.reference or "").strip()
            if not ref:
                continue
            candidates = self.sudo().search(
                [
                    ("company_id", "=", tx.company_id.id),
                    ("payment_ref", "=", ref),
                ]
            )
            tx_commercial = tx.partner_id.commercial_partner_id
            tx_iban = _clean_iban_str(
                tx.mandate_id.partner_bank_id.account_number
                if tx.mandate_id and tx.mandate_id.partner_bank_id
                else ""
            )
            matched_line = False
            for line in candidates:
                # Determine line currency and amount in EUR
                if line.foreign_currency_id and line.foreign_currency_id == eur:
                    line_amount = line.amount_currency
                elif (line.currency_id or line.company_id.currency_id) == eur:
                    line_amount = line.amount
                else:
                    continue
                if float_compare(line_amount, tx.amount, precision_rounding=eur.rounding) != 0:
                    continue
                # Partner match (commercial partner ID or case-insensitive partner_name)
                partner_ok = False
                if line.partner_id:
                    partner_ok = line.partner_id.commercial_partner_id == tx_commercial
                elif line.partner_name and tx_commercial.name:
                    partner_ok = (
                        line.partner_name.strip().lower() == tx_commercial.name.strip().lower()
                    )
                if not partner_ok:
                    continue
                # Optional IBAN match when statement line provides account_number
                line_iban = _clean_iban_str(line.account_number)
                if line_iban and tx_iban and line_iban != tx_iban:
                    continue
                matched_line = line
                break
            if matched_line:
                safe_tx = tx.with_context(payment_safe_write=True)
                safe_tx._record({custom_const.CUSTOM_STATE_DONE_KEY: True})
                if safe_tx.state == "pending":
                    safe_tx._set_done()
                confirmed_count += 1
        return confirmed_count
