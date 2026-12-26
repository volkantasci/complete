# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from lxml import etree
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountSaft(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("base.EUR").active = True
        cls.company = cls.env["res.company"].create(
            {
                "name": "Saft Export GmbH",
                "country_id": cls.env.ref("base.de").id,
                "currency_id": cls.env.ref("base.EUR").id,
                "vat": "DE123456788",
            }
        )
        admin = cls.env.ref("base.user_admin").sudo()
        admin.write({"company_ids": [Command.link(cls.company.id)]})
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.company.write(
            {
                "account_fiscal_country_id": cls.env.ref("base.de").id,
                "currency_id": cls.env.ref("base.EUR").id,
            }
        )
        cls.env.user.sudo().write({"company_ids": [Command.link(cls.company.id)]})
        cls.env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        Journal = cls.env["account.journal"].with_company(cls.company)
        cls.journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "general")], limit=1
        )
        Account = cls.env["account.account"].with_company(cls.company)
        cls.bank_account = Account.search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "asset_cash")], limit=1
        )
        cls.income_account = Account.search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "income")], limit=1
        )
        cls.expense_account = Account.search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "expense")], limit=1
        )
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Harbor Customer",
                "customer_rank": 1,
                "supplier_rank": 1,
                "vat": "FR40303265045",
                "country_id": cls.env.ref("base.de").id,
            }
        )
        tax_group = cls.env["account.tax.group"].create(
            {"name": "SAF-T Taxes", "company_id": cls.company.id}
        )
        cls.tax = cls.env["account.tax"].create(
            {
                "name": "SAF-T VAT 19",
                "amount": 19.0,
                "type_tax_use": "sale",
                "company_id": cls.company.id,
                "tax_group_id": tax_group.id,
            }
        )
        cls._post_move(date(2025, 12, 15), 1000.0)
        cls._post_move(date(2026, 3, 10), 250.0)
        cls.handler = cls.env["account.general.ledger.report.handler"]
        cls.options = {
            "main_company_id": cls.company.id,
            "company_ids": [cls.company.id],
            "date": {
                "filter": "custom",
                "date_from": "2026-01-01",
                "date_to": "2026-12-31",
            },
        }

    @classmethod
    def _post_move(cls, move_date, amount):
        move = (
            cls.env["account.move"]
            .with_company(cls.company)
            .create(
                {
                    "company_id": cls.company.id,
                    "move_type": "entry",
                    "journal_id": cls.journal.id,
                    "date": move_date,
                    "ref": f"SAFT {amount}",
                    "line_ids": [
                        Command.create(
                            {
                                "name": "Debit",
                                "account_id": cls.bank_account.id,
                                "partner_id": cls.partner.id,
                                "debit": amount,
                                "credit": 0.0,
                            }
                        ),
                        Command.create(
                            {
                                "name": "Credit",
                                "account_id": cls.income_account.id,
                                "partner_id": cls.partner.id,
                                "debit": 0.0,
                                "credit": amount,
                            }
                        ),
                    ],
                }
            )
        )
        move.action_post()
        return move

    def test_01_company_warnings_and_action(self):
        self.company.write(
            {
                "additional_identifiers": False,
                "phone": False,
                "city": False,
                "zip": False,
            }
        )
        warnings = self.handler._customize_warnings(None, self.options, [])
        self.assertEqual(len(warnings), 1)
        warning = warnings[0]
        self.assertEqual(warning["id"], "company_data_warning")
        self.assertEqual(warning["template"], "account_saft.company_data_warning")
        self.assertEqual(warning["action"]["res_model"], "res.company")
        self.assertEqual(warning["action"]["res_id"], self.company.id)
        action = self.handler.action_fill_company_details(self.options, {})
        self.assertEqual(action["res_model"], "res.company")
        self.company.write(
            {
                "additional_identifiers": {"company_id": "HRB 12345"},
                "phone": "+4912345678",
                "city": "Hamburg",
                "zip": "20095",
            }
        )
        self.assertFalse(self.handler._customize_warnings(None, self.options, []))
        self.company.write({"additional_identifiers": {"company_id": "X1"}})
        self.assertFalse(self.handler._customize_warnings(None, self.options, []))

    def test_02_report_extraction(self):
        values = self.handler._get_report_values(None, self.options)
        self.assertEqual(values["company"]["company_id"], "DE123456788")
        self.assertEqual(values["totals"]["number_of_entries"], 1)
        account = next(a for a in values["accounts"] if a["id"] == self.bank_account.id)
        self.assertAlmostEqual(account["opening_debit"], 1000.0, places=2)
        self.assertAlmostEqual(account["debit"], 250.0, places=2)
        self.assertAlmostEqual(account["closing_balance"], 1250.0, places=2)
        self.assertEqual(values["company"]["currency_code"], "EUR")
        self.assertTrue(values["customers"])
        self.assertTrue(values["suppliers"])
        self.assertTrue(values["taxes"])
        self.assertTrue(values["journals"])
        self.assertEqual(len(values["moves"]), 1)
        self.assertEqual(values["moves"][0]["ref"], "SAFT 250.0")
        self.assertAlmostEqual(values["totals"]["total_debit"], 250.0, places=2)
        self.assertAlmostEqual(values["totals"]["total_credit"], 250.0, places=2)
        self.assertIn("undistributed_earnings", values)
        self.assertAlmostEqual(values["undistributed_earnings"], -1250.0, places=2)
        self.assertFalse(self.handler._saft_get_account_type("income"))

    def test_03_qweb_xml_rendering(self):
        values = self.handler._get_report_values(None, self.options)
        rendered = self.env["ir.qweb"]._render("account_saft.saft_report", values)
        root = etree.fromstring(str(rendered).encode("utf-8"))
        self.assertEqual(etree.QName(root).localname, "AuditFile")
        header = root.find("{urn:OECD:StandardAuditFile-Tax:2.0}Header")
        self.assertIsNotNone(header)
        self.assertEqual(
            header.findtext("{urn:OECD:StandardAuditFile-Tax:2.0}CompanyID"), "DE123456788"
        )
        master = root.find("{urn:OECD:StandardAuditFile-Tax:2.0}MasterFiles")
        self.assertIsNotNone(master)
        self.assertTrue(master.findall(".//{urn:OECD:StandardAuditFile-Tax:2.0}Account"))
        entries = root.find("{urn:OECD:StandardAuditFile-Tax:2.0}GeneralLedgerEntries")
        self.assertIsNotNone(entries)
        self.assertEqual(
            entries.findtext("{urn:OECD:StandardAuditFile-Tax:2.0}NumberOfEntries"), "1"
        )

    def test_04_saft_prepare_report_values(self):
        values = self.handler._saft_prepare_report_values(None, self.options)
        for key in (
            "header",
            "company",
            "accounts",
            "customers",
            "suppliers",
            "taxes",
            "journals",
            "moves",
            "totals",
        ):
            self.assertIn(key, values)
        formatted = self.handler._get_formatted_account_vals_list(None, self.options)
        self.assertTrue(formatted)
        self.assertIn("opening_balance", formatted[0])
        self.assertIn("closing_balance", formatted[0])

    def test_A7_tax_base_description_omitted_for_unnamed_tax(self):
        """A7: omit the tax description for an empty name and truncate long names to 70 chars."""
        ns = "{urn:OECD:StandardAuditFile-Tax:2.0}"
        long_name = "T" * 95
        unnamed = self.env["account.tax"].create(
            {
                "name": "",
                "amount": 5.0,
                "type_tax_use": "sale",
                "company_id": self.company.id,
                "tax_group_id": self.tax.tax_group_id.id,
            }
        )
        long_tax = self.env["account.tax"].create(
            {
                "name": long_name,
                "amount": 7.01,
                "type_tax_use": "sale",
                "company_id": self.company.id,
                "tax_group_id": self.tax.tax_group_id.id,
            }
        )
        unnamed.amount = 5.01
        values = self.handler._get_report_values(None, self.options)
        rendered = self.env["ir.qweb"]._render("account_saft.saft_report", values)
        root = etree.fromstring(str(rendered).encode("utf-8"))
        tax_table = root.find(f".//{ns}TaxTable")
        self.assertIsNotNone(tax_table)
        tax_nodes = tax_table.findall(f"{ns}Tax")
        unnamed_node = next(
            node for node in tax_nodes if node.findtext(f"{ns}TaxCode") == str(unnamed.id)
        )
        self.assertIsNone(unnamed_node.find(f"{ns}TaxDescription"))
        self.assertNotIn(
            "TaxDescription", etree.tostring(unnamed_node, encoding="unicode")
        )
        self.assertEqual(unnamed_node.findtext(f"{ns}TaxPercentage"), "5.01")
        long_node = next(
            node for node in tax_nodes if node.findtext(f"{ns}TaxCode") == str(long_tax.id)
        )
        self.assertEqual(long_node.findtext(f"{ns}TaxDescription"), "T" * 70)
        self.assertEqual(long_node.findtext(f"{ns}TaxPercentage"), "7.01")
        normal_node = next(
            node for node in tax_nodes if node.findtext(f"{ns}TaxCode") == str(self.tax.id)
        )
        self.assertEqual(normal_node.findtext(f"{ns}TaxDescription"), "SAF-T VAT 19")
        # Other tax rows and extraction values are unchanged.
        tax_values = {tax["id"]: tax for tax in values["taxes"]}
        self.assertEqual(tax_values[unnamed.id]["name"], "")
        self.assertEqual(tax_values[unnamed.id]["amount"], 5.01)
        self.assertEqual(tax_values[long_tax.id]["name"], long_name)
        self.assertEqual(values["totals"]["number_of_entries"], 1)
