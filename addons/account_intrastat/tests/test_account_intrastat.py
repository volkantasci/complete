# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

import psycopg2
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountIntrastat(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_be = cls.env.ref("base.be")
        cls.country_de = cls.env.ref("base.de")
        cls.country_nl = cls.env.ref("base.nl")
        cls.env.ref("base.EUR").active = True
        cls.company = cls.env["res.company"].create(
            {
                "name": "Nordvik Intrastat ApS",
                "country_id": cls.env.ref("base.dk").id,
                "currency_id": cls.env.ref("base.EUR").id,
                "vat": "DK12345674",
                "city": "Aarhus",
                "zip": "8000",
                "phone": "+4512345678",
            }
        )
        admin = cls.env.ref("base.user_admin").sudo()
        admin.write({"company_ids": [Command.link(cls.company.id)]})
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.company.write(
            {
                "account_fiscal_country_id": cls.env.ref("base.dk").id,
                "currency_id": cls.env.ref("base.EUR").id,
            }
        )
        cls.env.user.sudo().write({"company_ids": [Command.link(cls.company.id)]})
        cls.env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        cls.tx_code = cls.env.ref("account_intrastat.intrastat_transaction_11")
        cls.transport_code = cls.env.ref("account_intrastat.intrastat_transport_3")
        cls.commodity = cls.env.ref("account_intrastat.intrastat_commodity_85011010")
        cls.service = cls.env.ref("account_intrastat.intrastat_service_S410")
        cls.company.write(
            {
                "intrastat_default_invoice_transaction_code_id": cls.tx_code.id,
                "intrastat_default_refund_transaction_code_id": cls.tx_code.id,
            }
        )
        Journal = cls.env["account.journal"].with_company(cls.company)
        cls.sale_journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        cls.purchase_journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "purchase")], limit=1
        )
        Account = cls.env["account.account"].with_company(cls.company)
        cls.income_account = Account.search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "income")], limit=1
        )
        cls.expense_account = Account.search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "expense")], limit=1
        )
        cls.partner_be = cls.env['res.partner'].create(
            {
                "name": "Belgian Buyer",
                "vat": "BE0477472701",
                "country_id": cls.country_be.id,
                "company_id": cls.company.id,
            }
        )
        cls.partner_de = cls.env["res.partner"].create(
            {
                "name": "German Supplier",
                "vat": "DE123456788",
                "country_id": cls.country_de.id,
                "company_id": cls.company.id,
            }
        )
        cls.goods_product = cls.env["product.product"].with_company(cls.company).create(
            {
                "name": "Synchronous Motor 4.5kW",
                "company_id": cls.company.id,
                "list_price": 100.0,
                "standard_price": 50.0,
                "intrastat_code_id": cls.commodity.id,
                "intrastat_supplementary_unit_amount": 1.0,
                "intrastat_origin_country_id": cls.country_de.id,
                "weight": 2.0,
            }
        )
        cls.service_product = cls.env["product.product"].with_company(cls.company).create(
            {
                "name": "Road Freight Service",
                "company_id": cls.company.id,
                "type": "service",
                "list_price": 200.0,
                "intrastat_code_id": cls.service.id,
                "intrastat_origin_country_id": cls.country_de.id,
            }
        )
        cls.invoice = (
            cls.env["account.move"]
            .with_company(cls.company)
            .create(
                {
                    "company_id": cls.company.id,
                    "move_type": "out_invoice",
                    "journal_id": cls.sale_journal.id,
                    "partner_id": cls.partner_be.id,
                    "partner_shipping_id": cls.partner_be.id,
                    "invoice_date": date(2026, 5, 10),
                    "date": date(2026, 5, 10),
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": cls.goods_product.id,
                                "name": "Synchronous Motor 4.5kW",
                                "quantity": 5.0,
                                "price_unit": 100.0,
                                "account_id": cls.income_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        cls.invoice.action_post()
        cls.bill = (
            cls.env["account.move"]
            .with_company(cls.company)
            .create(
                {
                    "company_id": cls.company.id,
                    "move_type": "in_invoice",
                    "journal_id": cls.purchase_journal.id,
                    "partner_id": cls.partner_de.id,
                    "invoice_date": date(2026, 6, 15),
                    "date": date(2026, 6, 15),
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": cls.goods_product.id,
                                "name": "Synchronous Motor 4.5kW",
                                "quantity": 3.0,
                                "price_unit": 50.0,
                                "account_id": cls.expense_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        cls.bill.action_post()
        cls.report = cls.env.ref("account_intrastat.intrastat_report")
        cls.report_services = cls.env.ref("account_intrastat.intrastat_report_services")

    def _period_options(self, **extra):
        return {
            "date": {
                "filter": "custom",
                "date_from": "2026-01-01",
                "date_to": "2026-12-31",
            },
            **extra,
        }

    @staticmethod
    def _cell(line, label):
        return next(cell for cell in line["columns"] if cell.get("expression_label") == label)

    def test_01_report_goods_calculation(self):
        self.assertEqual(self.invoice.intrastat_country_id, self.country_be)
        invoice_line = self.invoice.invoice_line_ids[0]
        self.assertEqual(invoice_line.intrastat_transaction_id, self.tx_code)
        self.assertEqual(invoice_line.intrastat_product_origin_country_id, self.country_de)
        info = self.report.get_report_information(self._period_options())
        lines = info["lines"]
        dispatch = next(row for row in lines if row["name"].startswith("Dispatch - BE0477472701"))
        self.assertIn("85011010", dispatch["name"])
        self.assertEqual(self._cell(dispatch, "system")["name"], "19 (Dispatch)")
        self.assertEqual(self._cell(dispatch, "country")["name"], "Belgium")
        self.assertEqual(self._cell(dispatch, "transaction")["name"], "11")
        self.assertEqual(self._cell(dispatch, "commodity")["name"], "85011010")
        self.assertEqual(self._cell(dispatch, "origin_country")["name"], "DE")
        self.assertAlmostEqual(self._cell(dispatch, "weight")["no_format"], 10.0, places=2)
        self.assertAlmostEqual(
            self._cell(dispatch, "supplementary_units")["no_format"], 5.0, places=2
        )
        self.assertAlmostEqual(self._cell(dispatch, "value")["no_format"], 500.0, places=2)
        arrival = next(row for row in lines if row["name"].startswith("Arrival - DE123456788"))
        self.assertEqual(self._cell(arrival, "system")["name"], "29 (Arrival)")
        self.assertAlmostEqual(self._cell(arrival, "value")["no_format"], 150.0, places=2)
        total = next(row for row in lines if row["id"] == "intrastat_total")
        self.assertAlmostEqual(self._cell(total, "value")["no_format"], 650.0, places=2)

    def test_02_report_services_and_variant(self):
        invoice = (
            self.env["account.move"]
            .with_company(self.company)
            .create(
                {
                    "company_id": self.company.id,
                    "move_type": "out_invoice",
                    "journal_id": self.sale_journal.id,
                    "partner_id": self.partner_be.id,
                    "partner_shipping_id": self.partner_be.id,
                    "invoice_date": date(2026, 7, 1),
                    "date": date(2026, 7, 1),
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": self.service_product.id,
                                "name": "Road Freight Service",
                                "quantity": 2.0,
                                "price_unit": 200.0,
                                "account_id": self.income_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        invoice.action_post()
        info = self.report_services.get_report_information(self._period_options())
        self.assertTrue(info["options"]["intrastat_services"])
        service_rows = [
            row for row in info["lines"] if row["name"].startswith("Dispatch - BE0477472701")
        ]
        self.assertTrue(service_rows)
        row = service_rows[-1]
        self.assertEqual(self._cell(row, "service")["name"], "S410")
        self.assertAlmostEqual(self._cell(row, "value")["no_format"], 400.0, places=2)
        self.assertEqual(
            [c["name"] for c in info["options"]["columns"]],
            [
                "System",
                "Country",
                "Region",
                "Service",
                "Origin Country",
                "Partner VAT",
                "Value",
                "In Currency",
            ],
        )

    def test_03_missing_data_warnings(self):
        partner = self.env["res.partner"].create(
            {"name": "No VAT Buyer", "country_id": self.country_nl.id}
        )
        product = self.env["product.product"].with_company(self.company).create(
            {
                "name": "Unclassified Item",
                "company_id": self.company.id,
                "list_price": 10.0,
            }
        )
        invoice = (
            self.env["account.move"]
            .with_company(self.company)
            .create(
                {
                    "move_type": "out_invoice",
                    "journal_id": self.sale_journal.id,
                    "partner_id": partner.id,
                    "partner_shipping_id": partner.id,
                    "invoice_date": date(2026, 8, 1),
                    "date": date(2026, 8, 1),
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": "Unclassified Item",
                                "quantity": 1.0,
                                "price_unit": 10.0,
                                "account_id": self.income_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        invoice.action_post()
        info = self.report.get_report_information(self._period_options())
        ids = {warning["id"] for warning in info["warnings"]}
        self.assertIn("intrastat_missing_vat", ids)
        self.assertIn("intrastat_missing_weight", ids)
        self.assertIn("intrastat_missing_commodity", ids)
        warning = next(w for w in info["warnings"] if w["id"] == "intrastat_missing_vat")
        self.assertEqual(warning["action"]["res_model"], "res.partner")
        self.assertEqual(warning["action"]["domain"][0][0], "id")

    def test_04_filters_and_columns(self):
        info = self.report.get_report_information(self._period_options(intrastat_type=["arrival"]))
        row_names = [row["name"] for row in info["lines"]]
        self.assertFalse(any(name.startswith("Dispatch") for name in row_names))
        info = self.report.get_report_information(
            self._period_options(intrastat_extended=False, intrastat_with_vat=True)
        )
        column_names = [col["name"] for col in info["options"]["columns"]]
        self.assertNotIn("Transport", column_names)
        self.assertNotIn("Region", column_names)
        self.assertTrue(any(row["name"].startswith("Dispatch") for row in info["lines"]))
        self.assertAlmostEqual(
            next(
                self._cell(row, "value")["no_format"]
                for row in info["lines"]
                if row["id"] == "intrastat_total"
            ),
            650.0,
            places=2,
        )

    def test_05_code_uniqueness_and_validity_warning(self):
        with self.assertRaises((psycopg2.IntegrityError, ValidationError)), self.env.cr.savepoint():
            self.env["account.intrastat.code"].create(
                {
                    "code": "85011010",
                    "name": "Duplicate motor",
                    "type": "commodity",
                }
            )
        expired = self.env["account.intrastat.code"].create(
            {
                "code": "990001",
                "name": "Expired code",
                "type": "commodity",
                "expiry_date": date.today() - timedelta(days=1),
            }
        )
        self.assertEqual(expired.display_name, "990001 Expired code")
        product = self.env["product.product"].create(
            {"name": "Expired Code Product", "intrastat_code_id": expired.id}
        )
        warning = product._check_active_intrastat_code()
        self.assertTrue(warning)
        self.assertIn("warning", warning)
        self.assertTrue(product._onchange_intrastat_code_id())

    def test_06_xlsx_export_and_returns_checks(self):
        result = self.report.export_to_xlsx({"report_id": self.report.id, **self._period_options()})
        self.assertEqual(result["file_type"], "xlsx")
        self.assertTrue(result["file_content"].startswith(b"PK"))
        return_type = self.env["account.return.type"].create(
            {
                "name": "Intrastat Goods Return",
                "category": "account_return",
                "is_intrastat_return_type": True,
                "report_id": self.report.id,
            }
        )
        return_rec = self.env["account.return"].create(
            {
                "name": "Intrastat 2026-05",
                "type_id": return_type.id,
                "date_from": date.fromisoformat("2026-05-01"),
                "date_to": date(2026, 5, 31),
                "company_id": self.company.id,
            }
        )
        self.assertTrue(return_rec.is_intrastat_return)
        return_rec._check_suite_common_intrastat_goods()
        self.assertTrue(return_rec.check_ids)
        self.assertIn("intrastat_missing_vat", return_rec.check_ids.mapped("code"))
        self.assertTrue(return_rec.action_reset_2_states())

    def test_07_region_setting_flag(self):
        settings = self.env["res.config.settings"].create({"company_id": self.company.id})
        self.assertFalse(settings.has_country_regions)
        self.env["account.intrastat.code"].create(
            {
                "code": "DK-81",
                "name": "Region Hovedstaden",
                "type": "region",
                "country_id": self.country_be.id,
            }
        )
        settings.invalidate_recordset(["company_country_id"])
        settings._compute_has_country_regions()
        self.assertFalse(settings.has_country_regions)
        self.env["account.intrastat.code"].create(
            {
                "code": "DK-82",
                "name": "Region Midtjylland",
                "type": "region",
                "country_id": self.env.ref("base.dk").id,
            }
        )
        settings._compute_has_country_regions()
        self.assertTrue(settings.has_country_regions)
