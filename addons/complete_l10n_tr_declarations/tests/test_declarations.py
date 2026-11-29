# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Deterministic GİB XSD and accounting tests for complete_l10n_tr_declarations."""

from __future__ import annotations

from datetime import date

from lxml import etree
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models.gib_xml import validate_gib_xml
from ..models.res_company import (
    extract_tr_tax_ids,
    format_vd_kodu,
    split_ebyn_title,
    split_turkish_phone,
)


@tagged("post_install", "-at_install")
class TestCompleteL10nTrDeclarations(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tr_country = cls.env.ref("base.tr")
        try_currency = cls.env.ref("base.TRY")
        try_currency.active = True

        cls.tax_office_ist = cls.env["l10n_tr.tax.office"].search(
            [("code", "=", 34247)], limit=1
        )
        cls.tax_office_ank = cls.env["l10n_tr.tax.office"].search(
            [("code", "=", 257), ("state_id.code", "=", "06")], limit=1
        )

        cls.company = cls.env["res.company"].create(
            {
                "name": "Anadolu Teknoloji Anonim Sirketi",
                "country_id": tr_country.id,
                "currency_id": try_currency.id,
                "vat": "1234567890",
                "phone": "+90 (212) 555 12 34",
                "email": "muhasebe@anadolu.test",
                "l10n_tr_tax_office_id": cls.tax_office_ist.id if cls.tax_office_ist else False,
                "tr_gib_vd_kodu": False if cls.tax_office_ist else "034247",
            }
        )
        cls.env["account.chart.template"].try_loading("tr", company=cls.company, install_demo=False)
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))

        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Marmara Ticaret Ltd. Sti.",
                "vat": "9876543217",
                "country_id": tr_country.id,
                "street": "Buyukdere Cad. No:10",
                "city": "Istanbul",
            }
        )
        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Ege Danismanlik A.S.",
                "vat": "1122334455",
                "country_id": tr_country.id,
                "street": "Ataturk Bulvari No:5",
                "city": "Izmir",
            }
        )
        cls.freelancer = cls.env["res.partner"].create(
            {
                "name": "Ahmet Yilmaz",
                "vat": "10000000146",
                "country_id": tr_country.id,
                "street": "Kizilay Sok. No:3",
                "city": "Ankara",
            }
        )

        cls.sale_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        cls.purchase_journal = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "purchase")], limit=1
        )
        cls.income_account = cls.env["account.account"].with_company(cls.company).search(
            [("code", "=like", "600%"), ("company_ids", "in", cls.company.id)], limit=1
        )
        cls.expense_account = cls.env["account.account"].with_company(cls.company).search(
            [("code", "=like", "770%"), ("company_ids", "in", cls.company.id)], limit=1
        )

        cls.accountant = new_test_user(
            cls.env,
            login="tr_decl_accountant",
            groups="account.group_account_user",
            company_id=cls.company.id,
            company_ids=[(6, 0, cls.company.ids)],
        )
        cls.manager = new_test_user(
            cls.env,
            login="tr_decl_manager",
            groups="account.group_account_manager",
            company_id=cls.company.id,
            company_ids=[(6, 0, cls.company.ids)],
        )

    def _tr_tax(self, suffix: str):
        ChartTemplate = self.env["account.chart.template"].with_company(self.company)
        tax = ChartTemplate.ref(suffix, raise_if_not_found=False)
        self.assertTrue(tax, f"Expected l10n_tr tax '{suffix}' to exist")
        return tax

    def _post_invoice(self, move_type, partner, inv_date, lines_spec, ref=None):
        journal = self.sale_journal if move_type.startswith("out_") else self.purchase_journal
        account = self.income_account if move_type.startswith("out_") else self.expense_account
        move = self.env["account.move"].with_company(self.company).create(
            {
                "move_type": move_type,
                "company_id": self.company.id,
                "journal_id": journal.id,
                "partner_id": partner.id,
                "invoice_date": inv_date,
                "date": inv_date,
                "ref": ref or False,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "name": name,
                            "account_id": account.id,
                            "quantity": 1.0,
                            "price_unit": price,
                            "tax_ids": [(6, 0, [t.id for t in taxes])],
                        },
                    )
                    for name, price, taxes in lines_spec
                ],
            }
        )
        move.action_post()
        return move

    def test_01_identity_and_vd_kodu_helpers(self):
        if self.tax_office_ist:
            self.assertEqual(format_vd_kodu(self.tax_office_ist), "034247")
        if self.tax_office_ank:
            self.assertEqual(format_vd_kodu(self.tax_office_ank), "006257")
        self.assertEqual(split_turkish_phone("+90 (212) 555-12-34"), ("212", "5551234"))
        self.assertEqual(split_turkish_phone("0312 444 99 88"), ("312", "4449988"))
        self.assertEqual(extract_tr_tax_ids("TR1234567890"), ("1234567890", ""))
        self.assertEqual(extract_tr_tax_ids("12345678901"), ("", "12345678901"))
        soyadi, adi = split_ebyn_title("Anadolu Teknoloji Anonim Sirketi Istanbul Subesi")
        self.assertLessEqual(len(soyadi), 30)
        self.assertGreaterEqual(len(soyadi), 2)
        self.assertTrue(adi)

    def test_02_kdv1_payable_carry_forward_and_xsd(self):
        # Month 1 (2026-01): heavy input VAT -> carried forward to Month 2
        self._post_invoice(
            "out_invoice",
            self.customer,
            date(2026, 1, 10),
            [("Std sale 20%", 1000.0, [self._tr_tax("tr_s_20")])],
        )
        self._post_invoice(
            "in_invoice",
            self.vendor,
            date(2026, 1, 15),
            [("Big purchase 20%", 5000.0, [self._tr_tax("tr_p_20")])],
        )

        decl_jan = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv1",
                "year": 2026,
                "month": "1",
            }
        )
        decl_jan.action_compute()
        self.assertAlmostEqual(decl_jan.total_base, 1000.0, places=2)
        self.assertAlmostEqual(decl_jan.calculated_vat, 200.0, places=2)
        self.assertAlmostEqual(decl_jan.total_deductible_vat, 1000.0, places=2)
        self.assertAlmostEqual(decl_jan.payable_tax, 0.0, places=2)
        self.assertAlmostEqual(decl_jan.carried_forward_vat, 800.0, places=2)

        decl_jan.action_confirm()
        self.assertEqual(decl_jan.state, "confirmed")
        self.assertTrue(decl_jan.xsd_valid, decl_jan.xsd_validation_log)
        xml_jan = bytes(decl_jan.xml_file)
        ok, msg = validate_gib_xml("kdv1", xml_jan)
        self.assertTrue(ok, msg)
        root_jan = etree.fromstring(xml_jan)
        self.assertEqual(root_jan.attrib["kodVer"], "KDV1_45")
        self.assertEqual(root_jan.findtext("ozel/sonrakiDonemeDevredenKDV"), "800.00")

        # Month 2 (2026-02): standard 20% + 10% + export 0% + 5/10 partial WH sales +
        # domestic purchase + 5/10 WH purchase; must inherit 800.00 carry-forward from Jan!
        self._post_invoice(
            "out_invoice",
            self.customer,
            date(2026, 2, 5),
            [
                ("Domestic 20%", 10000.0, [self._tr_tax("tr_s_20")]),
                ("Domestic 10%", 1000.0, [self._tr_tax("tr_s_10")]),
                ("Export 0%", 5000.0, [self._tr_tax("tr_s_0_ex")]),
                ("Partial WH 5/10", 2000.0, [self._tr_tax("tr_s_wh_20_5_10")]),
            ],
        )
        self._post_invoice(
            "in_invoice",
            self.vendor,
            date(2026, 2, 12),
            [
                ("Domestic pur 20%", 4000.0, [self._tr_tax("tr_p_20")]),
                ("WH pur 5/10", 1000.0, [self._tr_tax("tr_p_vat_wh_20_5_10")]),
            ],
        )

        decl_feb = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv1",
                "year": 2026,
                "month": "2",
                "credit_card_sales": 3000.0,
            }
        )
        decl_feb.action_compute()
        # Sales: 10000*20%=2000 + 1000*10%=100 + 2000*20%*(5/10)=200 -> base=13000, vat=2300
        self.assertAlmostEqual(decl_feb.total_base, 13000.0, places=2)
        self.assertAlmostEqual(decl_feb.calculated_vat, 2300.0, places=2)
        self.assertAlmostEqual(decl_feb.exempt_deliveries, 5000.0, places=2)
        self.assertAlmostEqual(decl_feb.monthly_deliveries, 18000.0, places=2)
        # YTD deliveries = Jan (1000) + Feb (18000) = 19000
        self.assertAlmostEqual(decl_feb.cumulative_deliveries, 19000.0, places=2)
        # Deductions: 101=800 (Jan carry) + 108=900 (800 + 100 non-WH half) + 109=100 (KDV-2 WH)
        self.assertAlmostEqual(decl_feb.previous_period_carried_vat, 800.0, places=2)
        self.assertAlmostEqual(decl_feb.total_deductible_vat, 1800.0, places=2)
        # Payable = 2300 - 1800 = 500
        self.assertAlmostEqual(decl_feb.payable_tax, 500.0, places=2)
        self.assertAlmostEqual(decl_feb.carried_forward_vat, 0.0, places=2)

        decl_feb.action_confirm()
        self.assertTrue(decl_feb.xsd_valid, decl_feb.xsd_validation_log)
        xml_feb = bytes(decl_feb.xml_file)
        root_feb = etree.fromstring(xml_feb)
        self.assertEqual(root_feb.findtext("ozel/odenmesiGerekenKDV"), "500.00")
        self.assertEqual(root_feb.findtext("ozel/krediKarti"), "3000.00")
        ded_codes = {
            n.findtext("indirimTuru"): n.findtext("vergi")
            for n in root_feb.findall("ozel/indirimler/indirim")
        }
        self.assertEqual(ded_codes, {"101": "800.00", "108": "900.00", "109": "100.00"})

    def test_03_kdv2_withholding_nil_and_xsd(self):
        # 2026-03: partial 5/10 WH bill + full 10/10 WH bill
        self._post_invoice(
            "in_invoice",
            self.vendor,
            date(2026, 3, 10),
            [
                ("Catering 5/10 WH", 1000.0, [self._tr_tax("tr_p_vat_wh_20_5_10")]),
                ("Full 10/10 WH", 500.0, [self._tr_tax("tr_p_vat_wh_20_10_10")]),
            ],
        )

        decl = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv2",
                "year": 2026,
                "month": "3",
            }
        )
        decl.action_compute()
        # 1000*20%*5/10 = 100 + 500*20%*10/10 = 100 -> base=1500, tax=200
        self.assertAlmostEqual(decl.total_base, 1500.0, places=2)
        self.assertAlmostEqual(decl.payable_tax, 200.0, places=2)
        self.assertFalse(decl.has_no_declaration)

        decl.action_confirm()
        self.assertTrue(decl.xsd_valid, decl.xsd_validation_log)
        xml_bytes = bytes(decl.xml_file)
        root = etree.fromstring(xml_bytes)
        self.assertEqual(root.attrib["kodVer"], "KDV2_16")
        self.assertEqual(root.findtext("ozel/odenmesiGereken"), "200.00")
        kesintiler = root.findall("ozel/kesintiler/kesinti")
        self.assertEqual(len(kesintiler), 2)
        self.assertEqual(kesintiler[0].findtext("vergiNo"), "1122334455")

        # Empty month 2026-04 -> <beyanimYok/> and valid against KDV2_16.xsd
        decl_nil = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv2",
                "year": 2026,
                "month": "4",
            }
        )
        decl_nil.action_confirm()
        self.assertTrue(decl_nil.has_no_declaration)
        self.assertTrue(decl_nil.xsd_valid, decl_nil.xsd_validation_log)
        root_nil = etree.fromstring(bytes(decl_nil.xml_file))
        self.assertIsNotNone(root_nil.find("beyanimYok"))

    def test_04_muhsgk_withholding_quarterly_nil_and_xsd(self):
        pr_wh = self._tr_tax("tr_pr_wh_20")
        rent_wh = self.env["account.tax"].with_company(self.company).create(
            {
                "name": "Kira Stopaji -20%",
                "type_tax_use": "purchase",
                "amount_type": "percent",
                "amount": -20.0,
                "company_id": self.company.id,
                "tr_gib_muhsgk_code": "041",
            }
        )

        self._post_invoice(
            "in_invoice",
            self.freelancer,
            date(2026, 5, 8),
            [("SMM Hizmeti", 10000.0, [pr_wh])],
            ref="SMM-2026-001",
        )
        self._post_invoice(
            "in_invoice",
            self.vendor,
            date(2026, 5, 20),
            [("Ofis Kirasi", 5000.0, [rent_wh])],
            ref="KIRA-2026-05",
        )

        decl = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "muhsgk",
                "period_type": "aylik",
                "year": 2026,
                "month": "5",
            }
        )
        decl.action_compute()
        self.assertAlmostEqual(decl.total_base, 15000.0, places=2)
        self.assertAlmostEqual(decl.payable_tax, 3000.0, places=2)
        decl.action_confirm()
        self.assertTrue(decl.xsd_valid, decl.xsd_validation_log)

        root = etree.fromstring(bytes(decl.xml_file))
        self.assertEqual(root.attrib["kodVer"], "MUHSGK_22")
        self.assertEqual(root.findtext("ozel/beyanimVarYok"), "1")
        self.assertEqual(root.findtext("ozel/odenecek"), "3000.00")
        codes = {
            n.findtext("turKodu"): n.findtext("kesintiTutari")
            for n in root.findall("ozel/matrahBildirimleri/matrahBildirimi")
        }
        self.assertEqual(codes, {"022": "2000.00", "041": "1000.00"})
        payees = root.findall("ozel/odemeBildirimleri/odemeBildirimi")
        self.assertEqual(len(payees), 2)

        # Quarterly MUHSGK (Q2: month 6 covers April-June) includes May entries
        decl_q = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "muhsgk",
                "period_type": "3aylik",
                "year": 2026,
                "month": "6",
            }
        )
        self.assertEqual(decl_q.date_from, date(2026, 4, 1))
        self.assertEqual(decl_q.date_to, date(2026, 6, 30))
        decl_q.action_confirm()
        self.assertTrue(decl_q.xsd_valid, decl_q.xsd_validation_log)
        self.assertAlmostEqual(decl_q.payable_tax, 3000.0, places=2)

        # Empty period -> beyanimVarYok = 2, still XSD-valid
        decl_nil = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "muhsgk",
                "period_type": "aylik",
                "year": 2026,
                "month": "7",
            }
        )
        decl_nil.action_confirm()
        self.assertTrue(decl_nil.xsd_valid, decl_nil.xsd_validation_log)
        root_nil = etree.fromstring(bytes(decl_nil.xml_file))
        self.assertEqual(root_nil.findtext("ozel/beyanimVarYok"), "2")

        # Invalid quarterly constraints
        with self.assertRaises(ValidationError):
            self.env["complete.tr.declaration"].create(
                {
                    "company_id": self.company.id,
                    "declaration_type": "kdv1",
                    "period_type": "3aylik",
                    "year": 2026,
                    "month": "3",
                }
            )
        with self.assertRaises(ValidationError):
            self.env["complete.tr.declaration"].create(
                {
                    "company_id": self.company.id,
                    "declaration_type": "muhsgk",
                    "period_type": "3aylik",
                    "year": 2026,
                    "month": "5",
                }
            )

    def test_05_damga_stamp_tax_and_xsd(self):
        self._post_invoice(
            "out_invoice",
            self.customer,
            date(2026, 8, 10),
            [("Sozlesme Damga", 100000.0, [self._tr_tax("tr_s_st_0948")])],
            ref="SOZ-2026-01",
        )
        self._post_invoice(
            "in_invoice",
            self.vendor,
            date(2026, 8, 18),
            [("Kira Kontrati", 50000.0, [self._tr_tax("tr_p_st_0189")])],
            ref="KIRA-2026-01",
        )

        decl = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "damga",
                "year": 2026,
                "month": "8",
            }
        )
        decl.action_compute()
        # 100000*0.948% = 948.00 + 50000*0.189% = 94.50 -> 1042.50
        self.assertAlmostEqual(decl.total_base, 150000.0, places=2)
        self.assertAlmostEqual(decl.payable_stamp_tax, 1042.50, places=2)
        decl.action_confirm()
        self.assertTrue(decl.xsd_valid, decl.xsd_validation_log)

        root = etree.fromstring(bytes(decl.xml_file))
        self.assertEqual(root.attrib["kodVer"], "DAMGA_5")
        self.assertEqual(root.findtext("ozel/toplamDamgaVergisi"), "1042.50")
        papers = root.findall("ozel/duzenlenenKagitlar/duzenlenenKagit")
        codes = [n.findtext("turu") for n in papers]
        self.assertEqual(sorted(codes), ["101", "104"])

    def test_06_guards_duplicates_reset_and_pdf(self):
        decl = self.env["complete.tr.declaration"].with_user(self.accountant).create(
            {
                "company_id": self.company.id,
                "declaration_type": "damga",
                "year": 2026,
                "month": "9",
            }
        )
        decl.action_confirm()

        # Confirmed record and lines are immutable to regular users
        with self.assertRaises(UserError):
            decl.with_user(self.accountant).write({"notes": "tamper"})
        with self.assertRaises(UserError):
            decl.with_user(self.accountant).unlink()
        with self.assertRaises(UserError):
            self.env["complete.tr.declaration.line"].with_user(self.accountant).create(
                {
                    "declaration_id": decl.id,
                    "section": "damga_paper",
                    "code": "101",
                    "tax_amount": 10.0,
                }
            )

        # Duplicate confirmed declaration refused
        dup = self.env["complete.tr.declaration"].with_user(self.accountant).create(
            {
                "company_id": self.company.id,
                "declaration_type": "damga",
                "year": 2026,
                "month": "9",
            }
        )
        with self.assertRaises(UserError):
            dup.action_confirm()

        # Regular accountant cannot reset; manager can
        with self.assertRaises(UserError):
            decl.with_user(self.accountant).action_reset_to_draft()
        decl.with_user(self.manager).action_reset_to_draft()
        self.assertEqual(decl.state, "draft")

        # QWeb PDF report renders without error
        decl.action_confirm()
        report = self.env.ref("complete_l10n_tr_declarations.action_report_tr_declaration")
        html, _ = report._render_qweb_html(report.id, [decl.id])
        self.assertIn(b"DAMGA_5", html)

    def test_07_refunds_adjustments_turkish_encoding_and_multicompany(self):
        # 1. Sales & purchase refunds reduce KDV-1 net base/tax cleanly
        self._post_invoice(
            "out_invoice",
            self.customer,
            date(2026, 10, 5),
            [("Sale", 5000.0, [self._tr_tax("tr_s_20")])],
        )
        self._post_invoice(
            "out_refund",
            self.customer,
            date(2026, 10, 12),
            [("Return", 1000.0, [self._tr_tax("tr_s_20")])],
        )
        self._post_invoice(
            "in_invoice",
            self.vendor,
            date(2026, 10, 6),
            [("Purchase", 2000.0, [self._tr_tax("tr_p_20")])],
        )
        self._post_invoice(
            "in_refund",
            self.vendor,
            date(2026, 10, 14),
            [("Vendor Return", 500.0, [self._tr_tax("tr_p_20")])],
        )

        # Separate company entries must NOT leak into self.company
        tr_country = self.env.ref("base.tr")
        other_company = self.env["res.company"].create(
            {
                "name": "Güneş Çelik İnşaat — A.Ş.",
                "country_id": tr_country.id,
                "currency_id": self.company.currency_id.id,
            }
        )
        # Missing tax office / VKN on other_company must be refused on XML generation
        bad_decl = self.env["complete.tr.declaration"].sudo().create(
            {
                "company_id": other_company.id,
                "declaration_type": "damga",
                "year": 2026,
                "month": "10",
            }
        )
        with self.assertRaises(UserError):
            bad_decl.action_generate_xml()

        decl = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv1",
                "year": 2026,
                "month": "10",
                "additional_vat": 50.0,
            }
        )
        decl.action_compute()
        # Net sales = 5000 - 1000 = 4000 (VAT 800) + additional 50 = 850
        # Net purchase VAT = (2000 - 500)*20% = 300 -> payable = 550
        self.assertAlmostEqual(decl.total_base, 4000.0, places=2)
        self.assertAlmostEqual(decl.calculated_vat, 800.0, places=2)
        self.assertAlmostEqual(decl.total_vat, 850.0, places=2)
        self.assertAlmostEqual(decl.total_deductible_vat, 300.0, places=2)
        self.assertAlmostEqual(decl.payable_tax, 550.0, places=2)
        decl.action_confirm()
        self.assertTrue(decl.xsd_valid, decl.xsd_validation_log)
        root = etree.fromstring(bytes(decl.xml_file))
        self.assertEqual(root.findtext("ozel/ilaveEdilecekKDV"), "50.00")

        # 2. Turkish ISO-8859-9 + em-dash sanitization in MUHSGK payee XML
        tr_partner = self.env["res.partner"].create(
            {
                "name": "Güneş Çelik İnşaat — Şti.",
                "vat": "1122334455",
                "country_id": tr_country.id,
                "street": "İstiklal Cad. Öğretmen Sok.",
                "city": "İstanbul",
            }
        )
        self._post_invoice(
            "in_invoice",
            tr_partner,
            date(2026, 11, 5),
            [("Hizmet", 2000.0, [self._tr_tax("tr_pr_wh_20")])],
            ref="SMM-TR-1",
        )
        decl_tr = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "muhsgk",
                "year": 2026,
                "month": "11",
            }
        )
        decl_tr.action_confirm()
        self.assertTrue(decl_tr.xsd_valid, decl_tr.xsd_validation_log)
        raw_xml = bytes(decl_tr.xml_file)
        self.assertIn(b"ISO-8859-9", raw_xml)
        decoded = raw_xml.decode("iso-8859-9")
        self.assertIn("Güneş Çelik İnşaat - Şti.", decoded)
