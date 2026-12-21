# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import os

from odoo import models
from odoo.exceptions import UserError

from .qif_parser import QIFParseError, is_qif, parse_qif_statements


class AccountStatementImport(models.TransientModel):
    _inherit = "account.statement.import"

    def _parse_file(self, data_file):
        if not is_qif(data_file):
            return super()._parse_file(data_file)
        journal_id = self.env.context.get("journal_id")
        journal = (
            self.env["account.journal"].browse(journal_id)
            if journal_id
            else self.env["account.journal"]
        )
        decimal_point = (journal.qif_decimal_point if journal else False) or "."
        date_format = (journal.qif_date_format if journal else False) or "day_first"
        try:
            statements = parse_qif_statements(
                data_file,
                decimal_point=decimal_point,
                date_format=date_format,
            )
        except QIFParseError as exc:
            raise UserError(
                self.env._("The QIF bank statement could not be read: %s", exc)
            ) from exc
        if journal:
            currency = journal.currency_id or journal.company_id.currency_id
        else:
            currency = self.env.company.currency_id
        currency_code = currency.name if currency else None
        filename = os.path.basename(self.statement_filename or "")
        statement_name = os.path.splitext(filename)[0].strip()
        for statement in statements:
            if statement_name:
                statement["name"] = statement_name
            for transaction in statement.get("transactions", []):
                self._match_qif_partner_bank(transaction)
        return currency_code, None, statements

    def _match_qif_partner_bank(self, transaction):
        if transaction.get("partner_id"):
            return
        payee = transaction.get("partner_name")
        if not payee:
            return
        bank = (
            self.env["res.partner.bank"]
            .sudo()
            .search([("partner_id.name", "=ilike", payee)], limit=1)
        )
        if bank:
            transaction["partner_id"] = bank.partner_id.id
            if not transaction.get("account_number"):
                transaction["account_number"] = bank.account_number
