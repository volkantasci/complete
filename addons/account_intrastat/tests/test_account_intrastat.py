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
        self.assertIn("intrastat_partners_without_vat", ids)
        self.assertIn("intrastat_missing_weight", ids)
        self.assertIn("intrastat_missing_commodity", ids)
        warning = next(w for w in info["warnings"] if w["id"] == "intrastat_partners_without_vat")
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
        self.assertIn("intrastat_partners_without_vat", return_rec.check_ids.mapped("code"))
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

    def test_A1_supplementary_units_round_once_after_grouping(self):
        """A1: convert to product UoM, sum per grouping, then round to two decimals."""
        unit = self.env.ref("uom.product_uom_unit")
        dozen = self.env.ref("uom.product_uom_dozen")
        combo = self.env["account.intrastat.code"].create(
            {
                "code": "99013100",
                "name": "Rounding test motor",
                "type": "commodity",
                "supplementary_unit": "p/st",
            }
        )
        product = self.env["product.product"].with_company(self.company).create(
            {
                "name": "Fractional supplementary motor",
                "company_id": self.company.id,
                "list_price": 25.0,
                "intrastat_code_id": combo.id,
                "intrastat_supplementary_unit_amount": 1.0288,
                "intrastat_origin_country_id": self.country_de.id,
                "uom_id": unit.id,
                "weight": 2.0,
            }
        )
        # 0.5 dozen converts to 6 product units; at 1.0288 supplementary units per product
        # unit each line contributes 6.1728. Two lines sum to 12.3456, which rounds to 12.35
        # after the sum (per-line rounding would give 6.17 + 6.17 = 12.34).
        qty = 0.5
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
                    "invoice_date": date(2026, 9, 10),
                    "date": date(2026, 9, 10),
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": "First fractional line",
                                "quantity": qty,
                                "product_uom_id": dozen.id,
                                "price_unit": 25.0,
                                "account_id": self.income_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        ),
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": "Second fractional line",
                                "quantity": qty,
                                "product_uom_id": dozen.id,
                                "price_unit": 25.0,
                                "account_id": self.income_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        ),
                    ],
                }
            )
        )
        invoice.action_post()
        entries = self.env["account.intrastat.report.handler"]._get_intrastat_entries(
            self._period_options(), services=False
        )
        grouped = [
            e for e in entries if e["move"].id == invoice.id and e["line"].product_id == product
        ]
        self.assertEqual(len(grouped), 2)
        self.assertAlmostEqual(grouped[0]["supplementary_units"], 6.1728, places=4)
        self.assertAlmostEqual(
            sum(e["supplementary_units"] for e in grouped), 12.3456, places=4
        )
        info = self.report.get_report_information(self._period_options())
        rows = [
            row
            for row in info["lines"]
            if "99013100" in row["name"]
            and row["name"].startswith("Dispatch - BE0477472701")
        ]
        self.assertTrue(rows)
        self.assertAlmostEqual(
            self._cell(rows[0], "supplementary_units")["no_format"], 12.35, places=2
        )
        # Weight and value aggregates keep their baseline (unrounded) behaviour.
        self.assertAlmostEqual(
            self._cell(rows[0], "weight")["no_format"], 12.0 * 2, places=4
        )
        self.assertAlmostEqual(
            self._cell(rows[0], "value")["no_format"], 25.0, places=2
        )
        # The services report has no goods supplementary-unit column or value.
        services_info = self.report_services.get_report_information(self._period_options())
        self.assertFalse(
            any(
                col.get("expression_label") == "supplementary_units"
                for col in services_info["options"]["columns"]
            )
        )

    def _range_options(self, date_from, date_to, **extra):
        return {
            "date": {"filter": "custom", "date_from": date_from, "date_to": date_to},
            **extra,
        }

    def _post_customer_invoice(self, partner, product, invoice_date, quantity=1.0, price=100.0):
        invoice = (
            self.env["account.move"]
            .with_company(self.company)
            .create(
                {
                    "company_id": self.company.id,
                    "move_type": "out_invoice",
                    "journal_id": self.sale_journal.id,
                    "partner_id": partner.id,
                    "partner_shipping_id": partner.id,
                    "invoice_date": invoice_date,
                    "date": invoice_date,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": product.name,
                                "quantity": quantity,
                                "price_unit": price,
                                "account_id": self.income_account.id,
                                "tax_ids": [Command.clear()],
                            }
                        )
                    ],
                }
            )
        )
        invoice.action_post()
        return invoice

    def _report_vat_values(self, info):
        return {
            self._cell(row, "partner_vat")["name"]
            for row in info["lines"]
            if str(row.get("id", "")).startswith("intrastat_group_")
            and row.get("columns")
            and any(c.get("expression_label") == "partner_vat" for c in row["columns"])
        }

    def _warning_ids(self, info):
        return {warning["id"]: warning for warning in info["warnings"]}

    def _warned_partner_ids(self, info):
        warning = next(
            (w for w in info["warnings"] if w["id"] == "intrastat_partners_without_vat"),
            None,
        )
        if not warning:
            return set()
        return set(warning["action"]["domain"][0][2])

    def test_A2_empty_and_whitespace_vat_is_missing(self):
        """A2: trimmed VAT display, placeholder and VAT filter for empty or whitespace VAT."""
        empty_vat = self.env["res.partner"].create(
            {
                "name": "Empty VAT Buyer",
                "vat": "",
                "country_id": self.country_be.id,
                "company_id": self.company.id,
            }
        )
        null_vat = self.env["res.partner"].create(
            {
                "name": "Null VAT Buyer",
                "country_id": self.country_be.id,
                "company_id": self.company.id,
            }
        )
        padded_vat = self.env["res.partner"].create(
            {
                "name": "Padded VAT Buyer",
                "vat": "FR40303265045",
                "country_id": self.env.ref("base.fr").id,
                "company_id": self.company.id,
            }
        )
        self.env.cr.execute(
            "UPDATE res_partner SET vat = %s WHERE id = %s",
            ("  FR40303265045  ", padded_vat.id),
        )
        padded_vat.invalidate_recordset(["vat"])
        for partner in (empty_vat, null_vat, padded_vat):
            self._post_customer_invoice(partner, self.goods_product, date(2026, 10, 1))
        options = self._range_options("2026-10-01", "2026-10-31")
        info = self.report.get_report_information(options)
        vat_values = self._report_vat_values(info)
        self.assertIn("QV999999999999", vat_values)
        self.assertIn("FR40303265045", vat_values)
        self.assertNotIn("  FR40303265045  ", vat_values)
        self.assertEqual(vat_values, {"QV999999999999", "FR40303265045"})
        self.assertEqual(empty_vat.vat, "")
        self.assertEqual(null_vat.vat, False)
        self.assertEqual(padded_vat.vat, "  FR40303265045  ")
        # Stored values are not rewritten by generating the report.
        self.env.cr.execute(
            "SELECT vat FROM res_partner WHERE id = %s", (empty_vat.id,)
        )
        self.assertEqual(self.env.cr.fetchone()[0], "")
        filtered = self.report.get_report_information(
            self._range_options("2026-10-01", "2026-10-31", intrastat_with_vat=True)
        )
        self.assertEqual(self._report_vat_values(filtered), {"FR40303265045"})
        # R4: the partners-without-VAT warning counts stored NULL VAT only.
        self.assertEqual(self._warned_partner_ids(info), {null_vat.id})
        # Posting additional invoices for these partners keeps the behaviour.
        self._post_customer_invoice(empty_vat, self.goods_product, date(2026, 10, 5))
        self._post_customer_invoice(padded_vat, self.goods_product, date(2026, 10, 5))
        info2 = self.report.get_report_information(options)
        self.assertIn("QV999999999999", self._report_vat_values(info2))
        self.assertIn("FR40303265045", self._report_vat_values(info2))
        filtered2 = self.report.get_report_information(
            self._range_options("2026-10-01", "2026-10-31", intrastat_with_vat=True)
        )
        self.assertEqual(self._report_vat_values(filtered2), {"FR40303265045"})
        self.assertEqual(self._warned_partner_ids(info2), {null_vat.id})

    def test_A3_refreshed_vat_warning_and_new_banners(self):
        """A3: one refreshed VAT warning plus origin and transport banners with list links."""
        partner = self.env["res.partner"].create(
            {"name": "No VAT Buyer", "country_id": self.country_nl.id}
        )
        product = self.env["product.product"].with_company(self.company).create(
            {
                "name": "No Origin Motor",
                "company_id": self.company.id,
                "list_price": 10.0,
                "intrastat_code_id": self.commodity.id,
                "weight": 1.0,
            }
        )
        invoice = self._post_customer_invoice(partner, product, date(2026, 11, 1), 1.0, 10.0)
        options = self._range_options("2026-11-01", "2026-11-30")
        info = self.report.get_report_information(options)
        warnings = self._warning_ids(info)
        self.assertIn("intrastat_partners_without_vat", warnings)
        self.assertNotIn("intrastat_missing_vat", warnings)
        self.assertIn("intrastat_missing_origin", warnings)
        self.assertIn("intrastat_missing_transport", warnings)
        self.assertEqual(
            sum(1 for key in warnings if "vat" in key),
            1,
            "exactly one VAT warning must be shown",
        )
        for key in (
            "intrastat_partners_without_vat",
            "intrastat_missing_origin",
            "intrastat_missing_transport",
        ):
            self.assertTrue(warnings[key]["action_text"])
            self.assertEqual(warnings[key]["level"], "warning")
        vat_action = warnings["intrastat_partners_without_vat"]["action"]
        self.assertEqual(vat_action["res_model"], "res.partner")
        self.assertEqual(vat_action["domain"], [("id", "in", [partner.id])])
        origin_action = warnings["intrastat_missing_origin"]["action"]
        self.assertEqual(origin_action["res_model"], "account.move.line")
        self.assertEqual(
            origin_action["domain"], [("id", "in", invoice.invoice_line_ids.ids)]
        )
        self.assertEqual(origin_action["view_mode"], "list,form")
        origin_view = self.env["ir.ui.view"].browse(origin_action["views"][0][0])
        self.assertIn("intrastat_product_origin_country_id", origin_view.arch_db)
        transport_action = warnings["intrastat_missing_transport"]["action"]
        self.assertEqual(transport_action["res_model"], "account.move")
        self.assertEqual(transport_action["domain"], [("id", "in", [invoice.id])])
        transport_view = self.env["ir.ui.view"].browse(transport_action["views"][0][0])
        self.assertIn("intrastat_transport_mode_id", transport_view.arch_db)
        handler = self.env["account.intrastat.report.handler"]
        self.assertEqual(
            handler.action_missing_partner(options)["domain"], vat_action["domain"]
        )
        self.assertEqual(
            handler.action_missing_origin_country(options)["domain"],
            origin_action["domain"],
        )
        self.assertEqual(
            handler.action_invalid_transport_mode(options)["domain"],
            transport_action["domain"],
        )
        # Undefined transaction codes: a qualifying line whose own stored code is blank
        # adds the first warning row; no automatic fix is offered. The line is computed
        # while the company default is clear, then the default is restored before the
        # report is generated and must not mask the blank line.
        self.env.flush_all()
        self.company.intrastat_default_invoice_transaction_code_id = False
        missing_tx_invoice = self._post_customer_invoice(
            self.partner_be, self.goods_product, date(2026, 11, 2)
        )
        missing_tx_invoice.intrastat_transport_mode_id = self.transport_code
        self.env.flush_all()
        self.company.intrastat_default_invoice_transaction_code_id = self.tx_code
        self.assertFalse(missing_tx_invoice.invoice_line_ids.intrastat_transaction_id)
        info_tx = self.report.get_report_information(options)
        tx_warnings = info_tx["warnings"]
        self.assertEqual(tx_warnings[0]["id"], "intrastat_missing_transaction")
        self.assertEqual(tx_warnings[0]["level"], "warning")
        self.assertNotIn("action", tx_warnings[0])
        self.assertTrue(tx_warnings[0]["message"])
        tx_entries = handler._get_intrastat_entries(options)
        self.assertEqual(
            handler._missing_transaction_ids(tx_entries),
            missing_tx_invoice.invoice_line_ids.ids,
        )
        missing_tx_entry = next(
            entry
            for entry in tx_entries
            if entry["line"] in missing_tx_invoice.invoice_line_ids
        )
        self.assertFalse(missing_tx_entry["transaction"])
        tx_group = next(
            row
            for row in info_tx["lines"]
            if row["name"].startswith("Dispatch - BE0477472701")
        )
        self.assertEqual(self._cell(tx_group, "transaction")["name"], "")
        # Correcting origin removes only the origin banner.
        product.intrastat_origin_country_id = self.country_de
        info2 = self.report.get_report_information(options)
        ids2 = set(self._warning_ids(info2))
        self.assertNotIn("intrastat_missing_origin", ids2)
        self.assertIn("intrastat_missing_transport", ids2)
        self.assertIn("intrastat_partners_without_vat", ids2)
        # Correcting transport removes the transport banner; the VAT banner remains.
        invoice.intrastat_transport_mode_id = self.transport_code
        info3 = self.report.get_report_information(options)
        ids3 = set(self._warning_ids(info3))
        self.assertNotIn("intrastat_missing_transport", ids3)
        self.assertIn("intrastat_partners_without_vat", ids3)
        # Setting the company default transport also clears the goods transport warning.
        invoice.intrastat_transport_mode_id = False
        self.company.intrastat_default_transport_mode_id = self.transport_code
        info4 = self.report.get_report_information(options)
        self.assertNotIn("intrastat_missing_transport", self._warning_ids(info4))
        self.company.intrastat_default_transport_mode_id = False

    def test_A4_warning_scope_and_empty_string_vat_boundary(self):
        """A4: services never raise origin/transport; empty VAT stays out of the VAT warning."""
        null_service_partner = self.env["res.partner"].create(
            {"name": "Null VAT Service Buyer", "country_id": self.country_nl.id}
        )
        empty_service_partner = self.env["res.partner"].create(
            {
                "name": "Empty VAT Service Buyer",
                "vat": "",
                "country_id": self.country_nl.id,
            }
        )
        whitespace_service_partner = self.env["res.partner"].create(
            {
                "name": "Whitespace VAT Service Buyer",
                "country_id": self.country_nl.id,
            }
        )
        self.env.cr.execute(
            "UPDATE res_partner SET vat = %s WHERE id = %s",
            ("   ", whitespace_service_partner.id),
        )
        whitespace_service_partner.invalidate_recordset(["vat"])
        for partner in (null_service_partner, empty_service_partner, whitespace_service_partner):
            self._post_customer_invoice(
                partner, self.service_product, date(2026, 12, 1), 1.0, 200.0
            )
        options = self._range_options("2026-12-01", "2026-12-31")
        service_info = self.report_services.get_report_information(options)
        service_warnings = self._warning_ids(service_info)
        self.assertIn("intrastat_partners_without_vat", service_warnings)
        self.assertNotIn("intrastat_missing_origin", service_warnings)
        self.assertNotIn("intrastat_missing_transport", service_warnings)
        self.assertEqual(self._warned_partner_ids(service_info), {null_service_partner.id})
        self.assertNotIn(empty_service_partner.id, self._warned_partner_ids(service_info))
        self.assertNotIn(whitespace_service_partner.id, self._warned_partner_ids(service_info))
        vat_values = self._report_vat_values(service_info)
        self.assertEqual(vat_values, {"QV999999999999"})
        filtered = self.report_services.get_report_information(
            self._range_options("2026-12-01", "2026-12-31", intrastat_with_vat=True)
        )
        self.assertEqual(self._report_vat_values(filtered), set())
        # The undefined-transaction warning also fires for qualifying service lines,
        # even with the company default transaction code set again before the report.
        self.env.flush_all()
        self.company.intrastat_default_invoice_transaction_code_id = False
        missing_tx_service = self._post_customer_invoice(
            self.partner_be, self.service_product, date(2026, 12, 3), 1.0, 200.0
        )
        self.env.flush_all()
        self.company.intrastat_default_invoice_transaction_code_id = self.tx_code
        self.assertFalse(missing_tx_service.invoice_line_ids.intrastat_transaction_id)
        tx_service_info = self.report_services.get_report_information(options)
        tx_service_warnings = tx_service_info["warnings"]
        self.assertEqual(tx_service_warnings[0]["id"], "intrastat_missing_transaction")
        self.assertNotIn("intrastat_missing_origin", tx_service_warnings)
        self.assertNotIn("intrastat_missing_transport", tx_service_warnings)
        handler = self.env["account.intrastat.report.handler"]
        self.assertEqual(
            handler._missing_transaction_ids(
                handler._get_intrastat_entries(options, services=True)
            ),
            missing_tx_service.invoice_line_ids.ids,
        )
        # A goods report over the same period never flags the service lines for origin/transport.
        goods_info = self.report.get_report_information(options)
        goods_warnings = self._warning_ids(goods_info)
        self.assertNotIn("intrastat_missing_origin", goods_warnings)
        self.assertNotIn("intrastat_missing_transport", goods_warnings)
