# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
from datetime import date

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestImportQIF(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref("base.EUR")
        cls.eur.write({"active": True})
        cls.partner = cls.env["res.partner"].create({"name": "Acme Supplies"})
        cls.env["res.partner.bank"].create(
            {
                "account_number": "ACME-001",
                "partner_id": cls.partner.id,
            }
        )
        cls.company_bank = cls.env["res.partner.bank"].create(
            {
                "account_number": "QIFBANK001",
                "partner_id": cls.env.company.partner_id.id,
            }
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "QIF Test Bank",
                "code": "QIFT",
                "type": "bank",
                "bank_account_id": cls.company_bank.id,
                "currency_id": cls.eur.id,
            }
        )

    @classmethod
    def _wizard(cls, data, filename="QIF Import 2026-12.qif"):
        return (
            cls.env["account.statement.import"]
            .with_context(journal_id=cls.journal.id)
            .create(
                {
                    "statement_file": base64.b64encode(data).decode(),
                    "statement_filename": filename,
                }
            )
        )

    def _import(self, data, filename="QIF Import 2026-12.qif"):
        return self._wizard(data, filename).import_file_button()

    @staticmethod
    def _qif_sample():
        return (
            "!Account\n"
            "NChecking\n"
            "TBank\n"
            "^\n"
            "!Type:Bank\n"
            "D10/12/2026\n"
            "T-25.50\n"
            "PAcme Supplies\n"
            "MInvoice 42\n"
            "N1001\n"
            "^\n"
            "D11/12/2026\n"
            "T100.00\n"
            "PCustomer Payment\n"
            "^\n"
        )

    def test_available_formats_and_defaults(self):
        formats = self.journal._get_bank_statements_available_import_formats()
        self.assertIn("QIF", formats)
        self.assertEqual(self.journal.qif_decimal_point, ".")
        self.assertEqual(self.journal.qif_date_format, "day_first")
        view = self.env.ref("account_bank_statement_import_qif.view_account_journal_form_inherited")
        self.assertIn("qif_decimal_point", view.arch)
        self.assertIn("qif_date_format", view.arch)

    def test_import_qif_day_first(self):
        data = self._qif_sample().encode()
        self._import(data, "QIF Import 2026-12.qif")
        statement = self.env["account.bank.statement"].search(
            [("name", "=", "QIF Import 2026-12")], limit=1
        )
        self.assertTrue(statement)
        self.assertEqual(len(statement.line_ids), 2)
        self.assertAlmostEqual(statement.balance_start, 0.0, places=2)
        self.assertAlmostEqual(statement.balance_end_real, 74.5, places=2)
        debit = statement.line_ids.filtered(lambda line: line.amount < 0)
        self.assertEqual(len(debit), 1)
        self.assertEqual(debit.payment_ref, "Acme Supplies")
        self.assertAlmostEqual(debit.amount, -25.5, places=2)
        self.assertEqual(debit.date, date(2026, 12, 10))
        self.assertEqual(debit.partner_id, self.partner)
        self.assertEqual(debit.ref, "1001")
        self.assertIn("Invoice 42", debit.narration or "")
        self.assertIn("qif-", debit.unique_import_id or "")
        credit = statement.line_ids.filtered(lambda line: line.amount > 0)
        self.assertEqual(credit.payment_ref, "Customer Payment")
        self.assertEqual(credit.date, date(2026, 12, 11))

    def test_import_qif_deduplicates(self):
        data = self._qif_sample().encode()
        self._import(data, "QIF Dedup.qif")
        count = self.env["account.bank.statement.line"].search_count(
            [("statement_id.name", "=", "QIF Dedup")]
        )
        self.assertEqual(count, 2)
        with self.assertRaises(UserError):
            self._import(data, "QIF Dedup.qif")
        self.assertEqual(
            self.env["account.bank.statement.line"].search_count(
                [("statement_id.name", "=", "QIF Dedup")]
            ),
            count,
        )

    def test_date_format_switches(self):
        data = (b"!Type:Bank\nD01/02/2026\nT10.00\nPTest\n^\n")
        wizard = self._wizard(data)
        self.journal.qif_date_format = "month_first"
        _, _, statements = wizard._parse_file(data)
        self.assertEqual(statements[0]["transactions"][0]["date"], date(2026, 1, 2))
        self.journal.qif_date_format = "day_first"
        _, _, statements = wizard._parse_file(data)
        self.assertEqual(statements[0]["transactions"][0]["date"], date(2026, 2, 1))

    def test_decimal_separator_setting(self):
        wizard = self._wizard(b"")
        data_comma = (b"!Type:Bank\nD10/12/2026\nT1.234,56\nPComma\n^\n")
        self.journal.qif_decimal_point = ","
        _, _, statements = wizard._parse_file(data_comma)
        self.assertAlmostEqual(statements[0]["transactions"][0]["amount"], 1234.56, places=2)
        data_dot = (b"!Type:Bank\nD10/12/2026\nT1,234.56\nPDot\n^\n")
        self.journal.qif_decimal_point = "."
        _, _, statements = wizard._parse_file(data_dot)
        self.assertAlmostEqual(statements[0]["transactions"][0]["amount"], 1234.56, places=2)

    def test_malformed_date_raises_user_error(self):
        data = (b"!Type:Bank\nD31/02/2026\nT10.00\nPBad\n^\n")
        with self.assertRaises(UserError):
            self._wizard(data)._parse_file(data)

    def test_malformed_amount_raises_user_error(self):
        data = (b"!Type:Bank\nD10/12/2026\nTnot-a-number\nPBad\n^\n")
        with self.assertRaises(UserError):
            self._wizard(data)._parse_file(data)

    def test_lowercase_and_ccard_type(self):
        data = (b"!type:ccard\nD10/12/26\nT-5.00\nPLower Payee\n^\n")
        _, _, statements = self._wizard(data)._parse_file(data)
        self.assertEqual(len(statements[0]["transactions"]), 1)
        self.assertEqual(statements[0]["transactions"][0]["date"], date(2026, 12, 10))

    def test_non_qif_file_is_delegated(self):
        data = b"not a bank statement file"
        with self.assertRaises(UserError) as caught:
            self._wizard(data)._parse_file(data)
        self.assertIn("not supported", str(caught.exception))
