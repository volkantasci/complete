# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Comprehensive tests for complete_l10n_tr_edefter with offline GİB XSD & Schematron checks."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from decimal import Decimal

from lxml import etree
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models.edefter_xml import (
    NSMAP_XPATH,
    check_edefter_schematron,
    validate_edefter_xml,
)


@tagged("post_install", "-at_install")
class TestTrEdefter(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tr = cls.env.ref("base.tr")
        cls.try_currency = cls.env.ref("base.TRY")
        cls.usd_currency = cls.env.ref("base.USD")
        cls.usd_currency.active = True

        cls.company = cls.env["res.company"].create(
            {
                "name": "Anadolu Teknoloji A.Ş.",
                "country_id": cls.tr.id,
                "currency_id": cls.try_currency.id,
            }
        )
        cls.env["account.chart.template"].try_loading("tr", company=cls.company, install_demo=False)

        cls.smmm = cls.env["res.partner"].create(
            {
                "name": "SMMM Ali Can",
                "street": "Cumhuriyet Cad. No: 10/15",
                "city": "Ankara",
                "zip": "06500",
                "country_id": cls.tr.id,
                "phone": "03122222222",
                "email": "smmm@anadolutek.com.tr",
            }
        )
        cls.company.partner_id.write(
            {
                "vat": "1234567890",
                "street": "Atatürk Bulvarı No: 26/4",
                "city": "Ankara",
                "zip": "06110",
                "country_id": cls.tr.id,
                "phone": "03121111111",
                "email": "info@anadolutek.com.tr",
                "website": "https://www.anadolutek.com.tr",
            }
        )
        cls.company.write(
            {
                "tr_edefter_nace_code": "62.01.01",
                "tr_edefter_building_no": "26/4",
                "tr_edefter_accountant_partner_id": cls.smmm.id,
                "tr_edefter_accountant_contract": "SMMM sözleşmesi, 2026-01-01, M10120",
                "tr_edefter_creator_name": "Ali Can",
                "tr_edefter_software_vkn": "1234567890",
                "tr_edefter_software_vendor": "Complete",
                "tr_edefter_include_tax_detail": True,
            }
        )

        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Marmara Ticaret Ltd. Şti.",
                "vat": "9876543217",
                "country_id": cls.tr.id,
                "is_company": True,
            }
        )
        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Ege Tedarik A.Ş.",
                "vat": "1122334455",
                "country_id": cls.tr.id,
                "is_company": True,
            }
        )

        cls.env_co = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        cls.sale_journal = cls.env_co["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        cls.purchase_journal = cls.env_co["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "purchase")], limit=1
        )
        cls.misc_journal = cls.env_co["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "general")], limit=1
        )
        cls.cash_journal = cls.env_co["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "cash")], limit=1
        )

        cls.tax_sale_20 = cls.env_co["account.tax"].search(
            [
                ("company_id", "=", cls.company.id),
                ("type_tax_use", "=", "sale"),
                ("amount", "=", 20.0),
                ("amount_type", "=", "percent"),
            ],
            limit=1,
        )
        cls.tax_purchase_20 = cls.env_co["account.tax"].search(
            [
                ("company_id", "=", cls.company.id),
                ("type_tax_use", "=", "purchase"),
                ("amount", "=", 20.0),
                ("amount_type", "=", "percent"),
            ],
            limit=1,
        )
        cls.acc_600 = cls.env_co["account.account"].search(
            [("code", "=like", "600%")], limit=1
        )
        cls.acc_770 = cls.env_co["account.account"].search(
            [("code", "=like", "770%")], limit=1
        )
        cls.acc_100 = cls.env_co["account.account"].search(
            [("code", "=like", "100%")], limit=1
        )
        cls.acc_102 = cls.env_co["account.account"].search(
            [("code", "=like", "102%")], limit=1
        )

        # Fixed USD rate: 1 USD = 40 TRY (0.025 USD per TRY)
        cls.env["res.currency.rate"].search(
            [("company_id", "=", cls.company.id), ("currency_id", "=", cls.usd_currency.id)]
        ).unlink()
        cls.env["res.currency.rate"].create(
            {
                "name": date(2026, 1, 1),
                "rate": 0.025,
                "currency_id": cls.usd_currency.id,
                "company_id": cls.company.id,
            }
        )

    def _post_sale_invoice(self, inv_date: date, amount: float, currency=None, ref="FTR20260001"):
        vals = {
            "company_id": self.company.id,
            "move_type": "out_invoice",
            "partner_id": self.customer.id,
            "journal_id": self.sale_journal.id,
            "invoice_date": inv_date,
            "date": inv_date,
            "ref": ref,
            "currency_id": (currency or self.try_currency).id,
            "invoice_line_ids": [
                Command.create(
                    {
                        "name": "Yazılım Hizmeti",
                        "account_id": self.acc_600.id,
                        "quantity": 1.0,
                        "price_unit": amount,
                        "tax_ids": [Command.set(self.tax_sale_20.ids)],
                    }
                )
            ],
        }
        move = self.env_co["account.move"].create(vals)
        move.action_post()
        return move

    def _post_purchase_bill(self, bill_date: date, amount: float, ref="ALIS20260001"):
        move = self.env_co["account.move"].create(
            {
                "company_id": self.company.id,
                "move_type": "in_invoice",
                "partner_id": self.vendor.id,
                "journal_id": self.purchase_journal.id,
                "invoice_date": bill_date,
                "date": bill_date,
                "ref": ref,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Ofis Gideri",
                            "account_id": self.acc_770.id,
                            "quantity": 1.0,
                            "price_unit": amount,
                            "tax_ids": [Command.set(self.tax_purchase_20.ids)],
                        }
                    )
                ],
            }
        )
        move.action_post()
        return move

    def _post_cash_misc(self, move_date: date, amount: float, doc_type=False, doc_desc=False):
        move = self.env_co["account.move"].create(
            {
                "company_id": self.company.id,
                "move_type": "entry",
                "journal_id": self.cash_journal.id if self.cash_journal else self.misc_journal.id,
                "date": move_date,
                "ref": "KASA-001",
                "tr_edefter_doc_type": doc_type,
                "tr_edefter_doc_type_desc": doc_desc,
                "line_ids": [
                    Command.create(
                        {
                            "name": "Kasaya nakit çekiş",
                            "account_id": self.acc_100.id,
                            "debit": amount,
                            "credit": 0.0,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Bankadan nakit çekiş",
                            "account_id": self.acc_102.id,
                            "debit": 0.0,
                            "credit": amount,
                        }
                    ),
                ],
            }
        )
        move.action_post()
        return move

    def test_01_full_monthly_package_xsd_and_schematron(self):
        """Generate Y, K, YB, KB, DR + ZIP from real TR moves and verify offline XSD+Schematron."""
        self._post_sale_invoice(date(2026, 3, 5), 10000.0, ref="SAT2026000001")
        self._post_purchase_bill(date(2026, 3, 12), 2500.0, ref="ALI2026000002")
        self._post_cash_misc(date(2026, 3, 18), 1500.0, doc_type="other", doc_desc="Banka Dekontu")
        # Multicurrency USD sale (100 USD = 4000 TRY + 800 TRY VAT)
        self._post_sale_invoice(
            date(2026, 3, 25), 100.0, currency=self.usd_currency, ref="USD2026000003"
        )

        pkg = self.env_co["complete.tr.edefter"].create(
            {
                "company_id": self.company.id,
                "year": 2026,
                "month": "03",
                "creation_date": date(2026, 4, 15),
            }
        )
        pkg.action_generate()

        self.assertEqual(pkg.state, "generated")
        self.assertTrue(pkg.validation_ok, pkg.validation_log)
        self.assertEqual(pkg.entry_count, 4)
        self.assertGreaterEqual(pkg.line_count, 10)
        self.assertAlmostEqual(pkg.total_debit, pkg.total_credit, places=2)

        # Verify filenames match GİB convention
        self.assertEqual(pkg.yevmiye_filename, "1234567890-202603-Y-000000.xml")
        self.assertEqual(pkg.kebir_filename, "1234567890-202603-K-000000.xml")
        self.assertEqual(pkg.yevmiye_berat_filename, "1234567890-202603-YB-000000.xml")
        self.assertEqual(pkg.kebir_berat_filename, "1234567890-202603-KB-000000.xml")
        self.assertEqual(pkg.defter_raporu_filename, "1234567890-202603-DR-000000.xml")

        # Validate all 5 XMLs independently against XSD and Schematron
        for code, fname, blob in (
            ("Y", pkg.yevmiye_filename, bytes(pkg.yevmiye_xml)),
            ("K", pkg.kebir_filename, bytes(pkg.kebir_xml)),
            ("YB", pkg.yevmiye_berat_filename, bytes(pkg.yevmiye_berat_xml)),
            ("KB", pkg.kebir_berat_filename, bytes(pkg.kebir_berat_xml)),
            ("DR", pkg.defter_raporu_filename, bytes(pkg.defter_raporu_xml)),
        ):
            self.assertEqual(validate_edefter_xml(blob, allow_unsigned=True), [], code)
            self.assertEqual(check_edefter_schematron(blob, code, fname), [], code)

        # Verify Berat tax details match actual postings:
        # 600 credit = 10000 + 4000 = 14000, 391 credit = 2000 + 800 = 2800, 191 debit = 500
        yb_tree = etree.fromstring(bytes(pkg.yevmiye_berat_xml))

        def berat_amt(acc_code: str, dc: str) -> Decimal:
            res = yb_tree.xpath(
                f"//gl-cor:entryDetail[gl-cor:account/gl-cor:accountMainID='{acc_code}' "
                f"and gl-cor:debitCreditCode='{dc}']/gl-cor:amount/text()",
                namespaces=NSMAP_XPATH,
            )
            return Decimal(res[0])

        self.assertEqual(berat_amt("600", "C"), Decimal("14000"))
        self.assertEqual(berat_amt("391", "C"), Decimal("2800"))
        self.assertEqual(berat_amt("191", "D"), Decimal("500"))
        self.assertEqual(berat_amt("601", "C"), Decimal("0"))
        self.assertEqual(berat_amt("602", "C"), Decimal("0"))

        # Verify multicurrency gl-muc:defaultCurrency & amountOriginalCurrency emitted in Yevmiye
        y_tree = etree.fromstring(bytes(pkg.yevmiye_xml))
        self.assertEqual(
            y_tree.xpath("//gl-muc:defaultCurrency/text()", namespaces=NSMAP_XPATH),
            ["iso4217:TRY"],
        )
        self.assertIn(
            "iso4217:USD",
            y_tree.xpath("//gl-muc:amountOriginalCurrency/text()", namespaces=NSMAP_XPATH),
        )

        # Verify bundle ZIP contains 5 GİB single-XML .zip files with matching internal XML names
        with zipfile.ZipFile(io.BytesIO(bytes(pkg.bundle_zip))) as outer_zf:
            inner_names = sorted(outer_zf.namelist())
            self.assertEqual(len(inner_names), 5)
            for inner_zip_name in inner_names:
                self.assertTrue(inner_zip_name.endswith(".zip"))
                with zipfile.ZipFile(io.BytesIO(outer_zf.read(inner_zip_name))) as inner_zf:
                    self.assertEqual(inner_zf.namelist(), [inner_zip_name[:-4] + ".xml"])

        # Confirm and lock period -> advances fiscalyear_lock_date and stores tr_book_entry_no
        pkg.action_validate()
        self.assertEqual(pkg.state, "validated")
        pkg.action_lock_period()
        self.assertEqual(pkg.state, "locked")
        self.assertEqual(self.company.fiscalyear_lock_date, date(2026, 3, 31))
        self.assertEqual(self.company.tr_book_stored_until, date(2026, 3, 31))

        # Render QWeb PDF summary report
        report = self.env.ref("complete_l10n_tr_edefter.action_report_tr_edefter_summary")
        html, _ = self.env["ir.actions.report"]._render_qweb_html(report.id, [pkg.id])
        self.assertIn(b"1234567890-202603-Y-000000.xml", html)

    def test_02_multi_month_gapless_numbering_continuation(self):
        """Second month in the same fiscal year continues entryNumberCounter & lineNumber."""
        self._post_sale_invoice(date(2026, 1, 10), 1000.0, ref="JAN-1")
        self._post_cash_misc(date(2026, 1, 20), 500.0)
        self._post_sale_invoice(date(2026, 2, 5), 2000.0, ref="FEB-1")

        jan = self.env_co["complete.tr.edefter"].create(
            {"company_id": self.company.id, "year": 2026, "month": "01"}
        )
        jan.action_generate()
        feb = self.env_co["complete.tr.edefter"].create(
            {"company_id": self.company.id, "year": 2026, "month": "02"}
        )
        feb.action_generate()

        self.assertTrue(jan.validation_ok, jan.validation_log)
        self.assertTrue(feb.validation_ok, feb.validation_log)

        jan_tree = etree.fromstring(bytes(jan.yevmiye_xml))
        feb_tree = etree.fromstring(bytes(feb.yevmiye_xml))
        jan_counters = [
            int(v)
            for v in jan_tree.xpath("//gl-cor:entryNumberCounter/text()", namespaces=NSMAP_XPATH)
        ]
        feb_counters = [
            int(v)
            for v in feb_tree.xpath("//gl-cor:entryNumberCounter/text()", namespaces=NSMAP_XPATH)
        ]
        self.assertEqual(jan_counters, [1, 2])
        self.assertEqual(feb_counters, [3])

        jan_lines = [
            int(v) for v in jan_tree.xpath("//gl-cor:lineNumber/text()", namespaces=NSMAP_XPATH)
        ]
        feb_lines = [
            int(v) for v in feb_tree.xpath("//gl-cor:lineNumber/text()", namespaces=NSMAP_XPATH)
        ]
        self.assertEqual(feb_lines[0], jan_lines[-1] + 1)

    def test_03_individual_tckn_branch_and_vergi_detaysiz(self):
        """11-digit TCKN emits 'Adı Soyadı', branch emits Şube No/Adı, and VERGI_DETAYSIZ works."""
        solo = self.env["res.company"].create(
            {
                "name": "Ahmet Yılmaz",
                "country_id": self.tr.id,
                "currency_id": self.try_currency.id,
            }
        )
        self.env["account.chart.template"].try_loading("tr", company=solo, install_demo=False)
        solo.partner_id.write(
            {
                "vat": "10000000146",
                "street": "İstiklal Cad. No: 5",
                "city": "İstanbul",
                "zip": "34430",
                "country_id": self.tr.id,
                "phone": "02121112233",
                "email": "ahmet@example.com.tr",
                "website": "https://ahmet.example.com.tr",
            }
        )
        solo.write(
            {
                "tr_edefter_nace_code": "69.20.02",
                "tr_edefter_building_no": "5",
                "tr_edefter_branch_no": "0001",
                "tr_edefter_branch_name": "Merkez Şube",
                "tr_edefter_accountant_partner_id": self.smmm.id,
                "tr_edefter_accountant_contract": "SMMM sözleşmesi, 2026-01-01, M99",
                "tr_edefter_include_tax_detail": False,
            }
        )
        env_solo = self.env(context={**self.env.context, "allowed_company_ids": [solo.id]})
        jrn = env_solo["account.journal"].search(
            [("company_id", "=", solo.id), ("type", "=", "general")], limit=1
        )
        acc_100 = env_solo["account.account"].search([("code", "=like", "100%")], limit=1)
        acc_102 = env_solo["account.account"].search([("code", "=like", "102%")], limit=1)
        mv = env_solo["account.move"].create(
            {
                "company_id": solo.id,
                "move_type": "entry",
                "journal_id": jrn.id,
                "date": date(2026, 5, 10),
                "line_ids": [
                    Command.create({"name": "Giriş", "account_id": acc_100.id, "debit": 250.0}),
                    Command.create({"name": "Çıkış", "account_id": acc_102.id, "credit": 250.0}),
                ],
            }
        )
        mv.action_post()

        pkg = env_solo["complete.tr.edefter"].create(
            {"company_id": solo.id, "year": 2026, "month": "05"}
        )
        pkg.action_generate()
        self.assertTrue(pkg.validation_ok, pkg.validation_log)

        yb_tree = etree.fromstring(bytes(pkg.yevmiye_berat_xml))
        self.assertEqual(
            yb_tree.xpath(
                "//gl-bus:organizationDescription/text()", namespaces=NSMAP_XPATH
            ),
            ["Adı Soyadı", "Şube No", "Şube Adı"],
        )
        self.assertEqual(
            yb_tree.xpath(
                "//gl-cor:identifierAuthorityCode/text()", namespaces=NSMAP_XPATH
            ),
            ["VERGI_DETAYSIZ"],
        )
        self.assertEqual(
            yb_tree.xpath("//gl-cor:accountingEntries/gl-cor:entryHeader", namespaces=NSMAP_XPATH),
            [],
        )

    def test_04_guards_drafts_duplicates_and_multicompany(self):
        """Enforce draft blocking, missing config, duplicate guard, immutability, multi-company."""
        # Unposted draft entry blocks generation when strict_no_drafts=True
        self.env_co["account.move"].create(
            {
                "company_id": self.company.id,
                "move_type": "entry",
                "journal_id": self.misc_journal.id,
                "date": date(2026, 6, 5),
                "line_ids": [
                    Command.create({"name": "D", "account_id": self.acc_100.id, "debit": 100.0}),
                    Command.create({"name": "C", "account_id": self.acc_102.id, "credit": 100.0}),
                ],
            }
        )
        pkg = self.env_co["complete.tr.edefter"].create(
            {"company_id": self.company.id, "year": 2026, "month": "06"}
        )
        with self.assertRaises(UserError):
            pkg.action_generate()

        # Duplicate period/part refused
        with self.assertRaises(UserError):
            self.env_co["complete.tr.edefter"].create(
                {"company_id": self.company.id, "year": 2026, "month": "06", "part_number": 0}
            )

        # Post a real move in July, validate package, then verify write/unlink guards
        self._post_cash_misc(date(2026, 7, 4), 300.0)
        july = self.env_co["complete.tr.edefter"].create(
            {"company_id": self.company.id, "year": 2026, "month": "07"}
        )
        july.action_generate()
        july.action_validate()
        with self.assertRaises(UserError):
            july.write({"part_number": 1})
        with self.assertRaises(UserError):
            july.unlink()

        # Missing NACE / SMMM config refused with clear error
        bare_co = self.env["res.company"].create(
            {"name": "Eksik Şirket A.Ş.", "country_id": self.tr.id}
        )
        bare_pkg = self.env["complete.tr.edefter"].create(
            {"company_id": bare_co.id, "year": 2026, "month": "07"}
        )
        with self.assertRaises(UserError):
            bare_pkg.action_generate()

        # Multi-company access isolation
        user_b = self.env["res.users"].create(
            {
                "name": "Other Company Accountant",
                "login": "other_edefter_acct",
                "company_id": bare_co.id,
                "company_ids": [Command.set([bare_co.id])],
                "group_ids": [Command.set([self.env.ref("account.group_account_invoice").id])],
            }
        )
        with self.assertRaises(AccessError):
            july.with_user(user_b).read(["name"])
