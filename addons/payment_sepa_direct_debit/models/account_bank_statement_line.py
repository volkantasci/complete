# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Bank statement line matching scheduler for pending online SEPA Direct Debit transactions."""

import re

from odoo import api, models
from odoo.addons.payment_custom import const as custom_const
from odoo.tools.float_utils import float_compare


def _normalize_iban_key(text):
    return re.sub(r"\s+", "", text or "").upper()


def _extract_eur_amount(stmt_line, euro):
    if stmt_line.foreign_currency_id == euro:
        return stmt_line.amount_currency
    if (stmt_line.currency_id or stmt_line.company_id.currency_id) == euro:
        return stmt_line.amount
    return None


def _statement_matches_tx(stmt_line, tx_rec, euro, holder, expected_iban):
    eur_amt = _extract_eur_amount(stmt_line, euro)
    if (
        eur_amt is None
        or float_compare(eur_amt, tx_rec.amount, precision_rounding=euro.rounding) != 0
    ):
        return False
    if stmt_line.partner_id:
        same_party = stmt_line.partner_id.commercial_partner_id == holder
    else:
        same_party = bool(
            stmt_line.partner_name
            and holder.name
            and stmt_line.partner_name.strip().lower() == holder.name.strip().lower()
        )
    if not same_party:
        return False
    stmt_iban = _normalize_iban_key(stmt_line.account_number)
    return not (stmt_iban and expected_iban and stmt_iban != expected_iban)


_CUSTOM_CODE = "custom"
_SDD_CUSTOM_MODE = "sepa_direct_debit"


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        job = self.env.ref(
            "payment_sepa_direct_debit.cron_auto_confirm_paid_sepa_txs", raise_if_not_found=False
        )
        if job:
            job.sudo()._trigger()
        return created

    @api.model
    def _cron_confirm_sepa_transactions(self) -> int:
        """Confirm pending EUR online SEPA transactions matched by imported bank statement lines."""
        euro = self.env.ref("base.EUR", raise_if_not_found=False)
        if not euro:
            return 0
        pending = (
            self.env["payment.transaction"]
            .sudo()
            .search(
                [
                    ("currency_id", "=", euro.id),
                    ("provider_id.custom_mode", "=", _SDD_CUSTOM_MODE),
                    ("provider_id.code", "=", _CUSTOM_CODE),
                    ("state", "=", "pending"),
                ]
            )
        )
        matched_total = 0
        for tx_rec in pending:
            ref_code = (tx_rec.reference or "").strip()
            if not ref_code:
                continue
            holder = tx_rec.partner_id.commercial_partner_id
            bank_rec = tx_rec.mandate_id.partner_bank_id
            expected_iban = _normalize_iban_key(bank_rec.account_number if bank_rec else "")
            pool = self.sudo().search(
                [("payment_ref", "=", ref_code), ("company_id", "=", tx_rec.company_id.id)]
            )
            if any(_statement_matches_tx(row, tx_rec, euro, holder, expected_iban) for row in pool):
                writable = tx_rec.with_context(payment_safe_write=True)
                writable._record({custom_const.CUSTOM_STATE_DONE_KEY: True})
                if writable.state == "pending":
                    writable._set_done()
                matched_total += 1
        return matched_total
