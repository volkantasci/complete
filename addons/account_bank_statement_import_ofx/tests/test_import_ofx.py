# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
from datetime import date

from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase


class TestImportOFX(TransactionCase):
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
                "account_number": "OFXACCT001",
                "partner_id": cls.env.company.partner_id.id,
            }
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "OFX Test Bank",
                "code": "OFXT",
                "type": "bank",
                "bank_account_id": cls.company_bank.id,
                "currency_id": cls.eur.id,
            }
        )

    @classmethod
    def _wizard(cls, data, filename="OFX Import 2026-12.ofx"):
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

    def _import(self, data, filename="OFX Import 2026-12.ofx"):
        return self._wizard(data, filename).import_file_button()

    @staticmethod
    def _ofx_v1(
        transactions=None,
        currency="EUR",
        account="OFXACCT001",
        ledger="100.00",
        encoding="USASCII",
        charset="1252",
    ):
        if transactions is None:
            transactions = [
                ("DEBIT", "20261210120000", "-25.50", "OFX1", "Acme Supplies", "Invoice 42"),
                ("CREDIT", "20261211120000", "100.00", "OFX2", "Customer Payment", ""),
            ]
        transaction_xml = "".join(
            "<STMTTRN>"
            f"<TRNTYPE>{trntype}"
            f"<DTPOSTED>{posted}"
            f"<TRNAMT>{amount}"
            f"<FITID>{fitid}"
            + (f"<NAME>{name}" if name else "")
            + (f"<MEMO>{memo}" if memo else "")
            + "</STMTTRN>"
            for trntype, posted, amount, fitid, name, memo in transactions
        )
        ledger_xml = (
            f"<LEDGERBAL><BALAMT>{ledger}<DTASOF>20261211</LEDGERBAL>"
            if ledger
            else ""
        )
        return (
            "OFXHEADER:100\n"
            "DATA:OFXSGML\n"
            "VERSION:102\n"
            "SECURITY:NONE\n"
            f"ENCODING:{encoding}\n"
            f"CHARSET:{charset}\n"
            "COMPRESSION:NONE\n"
            "OLDFILEUID:NONE\n"
            "NEWFILEUID:NONE\n\n"
            "<OFX>"
            "<SIGNONMSGSRSV1><SONRS><STATUS><CODE>0<SEVERITY>INFO</STATUS>"
            "<DTSERVER>20261211120000<LANGUAGE>ENG</SONRS></SIGNONMSGSRSV1>"
            "<BANKMSGSRSV1><STMTTRNRS><TRNUID>1"
            "<STATUS><CODE>0<SEVERITY>INFO</STATUS>"
            "<STMTRS>"
            f"<CURDEF>{currency}"
            "<BANKACCTFROM>"
            "<BANKID>123456789"
            f"<ACCTID>{account}"
            "<ACCTTYPE>CHECKING"
            "</BANKACCTFROM>"
            "<BANKTRANLIST>"
            "<DTSTART>20261201"
            "<DTEND>20261231"
            f"{transaction_xml}"
            "</BANKTRANLIST>"
            f"{ledger_xml}"
            "</STMTRS>"
            "</STMTTRNRS></BANKMSGSRSV1>"
            "</OFX>"
        )

    @staticmethod
    def _ofx_v2(currency="EUR", account="OFXACCT001", ledger="50.00"):
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            "<OFX>\n"
            "  <BANKMSGSRSV1>\n"
            "    <STMTTRNRS>\n"
            "      <TRNUID>1</TRNUID>\n"
            "      <STMTRS>\n"
            f"        <CURDEF>{currency}</CURDEF>\n"
            "        <BANKACCTFROM>\n"
            "          <BANKID>123456789</BANKID>\n"
            f"          <ACCTID>{account}</ACCTID>\n"
            "          <ACCTTYPE>CHECKING</ACCTTYPE>\n"
            "        </BANKACCTFROM>\n"
            "        <BANKTRANLIST>\n"
            "          <DTSTART>20261201</DTSTART>\n"
            "          <DTEND>20261231</DTEND>\n"
            "          <STMTTRN>\n"
            "            <TRNTYPE>DEBIT</TRNTYPE>\n"
            "            <DTPOSTED>20261215120000</DTPOSTED>\n"
            "            <TRNAMT>-12.34</TRNAMT>\n"
            "            <FITID>V2FIT1</FITID>\n"
            "            <NAME>Vendor V2</NAME>\n"
            "            <MEMO>Memo V2</MEMO>\n"
            "          </STMTTRN>\n"
            "        </BANKTRANLIST>\n"
            f"        <LEDGERBAL><BALAMT>{ledger}</BALAMT><DTASOF>20261215</DTASOF></LEDGERBAL>\n"
            "      </STMTRS>\n"
            "    </STMTTRNRS>\n"
            "  </BANKMSGSRSV1>\n"
            "</OFX>\n"
        )

    def test_available_formats_include_ofx(self):
        formats = self.journal._get_bank_statements_available_import_formats()
        self.assertIn("OFX", formats)

    def test_import_ofx_v1_sgml(self):
        data = self._ofx_v1().encode()
        self._import(data, "OFX Import 2026-12.ofx")
        statement = self.env["account.bank.statement"].search(
            [("name", "=", "OFX Import 2026-12")], limit=1
        )
        self.assertTrue(statement)
        self.assertAlmostEqual(statement.balance_end_real, 100.0, places=2)
        self.assertAlmostEqual(statement.balance_start, 25.5, places=2)
        self.assertEqual(len(statement.line_ids), 2)
        debit = statement.line_ids.filtered(lambda line: line.amount < 0)
        self.assertEqual(len(debit), 1)
        self.assertEqual(debit.payment_ref, "Acme Supplies")
        self.assertAlmostEqual(debit.amount, -25.5, places=2)
        self.assertEqual(debit.date, date(2026, 12, 10))
        self.assertEqual(debit.partner_id, self.partner)
        self.assertIn("OFX1", debit.unique_import_id or "")
        self.assertIn("Invoice 42", debit.narration or "")
        credit = statement.line_ids.filtered(lambda line: line.amount > 0)
        self.assertEqual(credit.payment_ref, "Customer Payment")
        self.assertEqual(credit.date, date(2026, 12, 11))

    def test_import_ofx_v1_deduplicates(self):
        data = self._ofx_v1().encode()
        self._import(data, "OFX Dedup.ofx")
        line_count = self.env["account.bank.statement.line"].search_count(
            [("statement_id.name", "=", "OFX Dedup")]
        )
        self.assertEqual(line_count, 2)
        with self.assertRaises(UserError):
            self._import(data, "OFX Dedup.ofx")
        self.assertEqual(
            self.env["account.bank.statement.line"].search_count(
                [("statement_id.name", "=", "OFX Dedup")]
            ),
            line_count,
        )

    def test_import_ofx_v2_xml(self):
        data = self._ofx_v2().encode()
        self._import(data, "OFX V2.ofx")
        statement = self.env["account.bank.statement"].search(
            [("name", "=", "OFX V2")], limit=1
        )
        self.assertTrue(statement)
        self.assertAlmostEqual(statement.balance_end_real, 50.0, places=2)
        self.assertAlmostEqual(statement.balance_start, 62.34, places=2)
        line = statement.line_ids
        self.assertEqual(len(line), 1)
        self.assertAlmostEqual(line.amount, -12.34, places=2)
        self.assertEqual(line.date, date(2026, 12, 15))
        self.assertEqual(line.payment_ref, "Vendor V2")
        self.assertIn("V2FIT1", line.unique_import_id or "")
        self.assertIn("Memo V2", line.narration or "")

    def test_declared_encoding_fallback(self):
        data = self._ofx_v1(
            transactions=[
                ("DEBIT", "20261210120000", "-10.00", "ENC1", "Caf\u00e9 Supplies", "")
            ]
        ).encode("cp1252")
        self._import(data, "Encoded OFX.ofx")
        statement = self.env["account.bank.statement"].search(
            [("name", "=", "Encoded OFX")], limit=1
        )
        self.assertTrue(statement)
        self.assertEqual(statement.line_ids.payment_ref, "Cafe Supplies")

    def test_undecodable_file_raises_user_error(self):
        data = self._ofx_v1().encode("ascii").replace(b"Acme Supplies", b"Bad \x81 Name")
        with self.assertRaisesRegex(UserError, "could not be read"):
            self._import(data, "Broken OFX.ofx")

    def test_invalid_transaction_date_raises_user_error(self):
        data = self._ofx_v1(
            transactions=[
                ("DEBIT", "20261301", "-10.00", "BAD1", "Bad Date", "")
            ]
        ).encode()
        with self.assertRaises(UserError):
            self._import(data, "Bad Date OFX.ofx")

    def test_non_ofx_file_is_delegated(self):
        data = b"not a bank statement file"
        with self.assertRaises(UserError) as caught:
            self._wizard(data)._parse_file(data)
        self.assertIn("not supported", str(caught.exception))

    def test_ofx_header_after_1024_bytes_is_not_detected(self):
        data = b"x" * 1100 + self._ofx_v1().encode()
        with self.assertRaises(UserError) as caught:
            self._wizard(data)._parse_file(data)
        self.assertIn("not supported", str(caught.exception))
