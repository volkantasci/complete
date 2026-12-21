# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import os

from odoo import models
from odoo.addons.base.models.res_partner_bank import sanitize_account_number
from odoo.exceptions import UserError

from .ofx_parser import OFXParseError, is_ofx, parse_ofx


class AccountStatementImport(models.TransientModel):
    _inherit = "account.statement.import"

    def _parse_file(self, data_file):
        if not is_ofx(data_file):
            return super()._parse_file(data_file)
        try:
            parsed = parse_ofx(data_file)
        except OFXParseError as exc:
            raise UserError(
                self.env._("The OFX bank statement could not be read: %s", exc)
            ) from exc
        if isinstance(parsed, list):
            return [self._prepare_ofx_statement_data(item) for item in parsed]
        return self._prepare_ofx_statement_data(parsed)

    def _prepare_ofx_statement_data(self, parsed):
        currency_code, account_number, statements = parsed
        filename = os.path.basename(self.statement_filename or "")
        statement_name = os.path.splitext(filename)[0].strip()
        for statement in statements:
            if statement_name:
                statement["name"] = statement_name
            for transaction in statement.get("transactions", []):
                self._match_ofx_partner_bank(transaction)
        return currency_code, account_number, statements

    def _match_ofx_partner_bank(self, transaction):
        if transaction.get("partner_id"):
            return
        banks = self.env["res.partner.bank"].sudo()
        bank = None
        if transaction.get("account_number"):
            sanitized = sanitize_account_number(transaction["account_number"])
            if sanitized:
                bank = banks.search(
                    [("sanitized_account_number", "=", sanitized)], limit=1
                )
        if not bank and transaction.get("partner_name"):
            bank = banks.search(
                [("partner_id.name", "=ilike", transaction["partner_name"])],
                limit=1,
            )
        if bank:
            transaction["partner_id"] = bank.partner_id.id
            if not transaction.get("account_number"):
                transaction["account_number"] = bank.account_number
