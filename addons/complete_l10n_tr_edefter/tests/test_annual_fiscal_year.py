# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Full fiscal-year end-to-end integration test across all 9 Türkiye statutory modules.

Drives a realistic Turkish joint-stock company (A.Ş.) across an entire calendar year
(2025-01-01 to 2025-12-31) plus the 2026-01-01 opening entry, exercising:
  1. complete_l10n_tr_rates (TCMB bulletins & FX rate lookup)
  2. complete_l10n_tr_declarations (KDV-1 carry-forward, KDV-2 withholding, MUHSGK, DAMGA_5)
  3. complete_l10n_tr_cheques (customer & issued cheque bordro lifecycles)
  4. complete_l10n_tr_payroll (5510/193/7349 monthly Bordro + MUHSGK XML bridge)
  5. complete_l10n_tr_revaluation (VUK 280 Dec 31 FX valuation -> 646 / 656)
  6. complete_l10n_tr_closing (6-step 7/A reflection, 690/691/692/590, Kapanış & Açılış)
  7. complete_l10n_tr_statements (MSUGT Ayrıntılı Bilanço & Gelir Tablosu before/after closing)
  8. complete_l10n_tr_books (Yevmiye, Defter-i Kebir, Mizan agreement & gapless madde no)
  9. complete_l10n_tr_edefter (GİB XBRL-GL Y/K/YB/KB/DR + ZIP, XSD & Schematron, period lock)
"""

from __future__ import annotations

import io
import unittest
import zipfile
from datetime import date, timedelta

from lxml import etree
from odoo import Command
from odoo.tests import TransactionCase, tagged

from ..models.edefter_xml import NSMAP_XPATH, check_edefter_schematron, validate_edefter_xml

REQUIRED_SIBLING_MODELS = (
    "l10n.tr.tcmb.bulletin",
    "complete.tr.cheque",
    "complete.tr.revaluation",
    "complete.tr.declaration",
    "complete.tr.statement.run",
    "complete.tr.book.wizard",
    "complete.tr.reflection.rule",
    "complete.tr.payroll.parameter",
)


@tagged("post_install", "-at_install")
class TestTrAnnualFiscalYearFlow(TransactionCase):
    """Twelve-month statutory lifecycle of a Turkish company from Jan 1 to next-year Jan 1."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        missing = [m for m in REQUIRED_SIBLING_MODELS if m not in cls.env]
        if missing:
            raise unittest.SkipTest(
                f"Full Türkiye statutory suite not co-installed (missing: {', '.join(missing)})"
            )

        cls.tr_country = cls.env.ref("base.tr")
        cls.try_currency = cls.env.ref("base.TRY")
        cls.usd_currency = cls.env.ref("base.USD")
        (cls.try_currency | cls.usd_currency).active = True

        cls.company = cls.env["res.company"].create(
            {
                "name": "Anadolu Makine ve Yazilim A.S.",
                "country_id": cls.tr_country.id,
                "currency_id": cls.try_currency.id,
                "fiscalyear_last_month": "12",
                "fiscalyear_last_day": 31,
                "vat": "1234567890",
                "phone": "+90 (212) 555 12 34",
                "email": "muhasebe@anadolumakine.test",
                "tr_gib_vd_kodu": "034247",
            }
        )
        cls.env.user.company_ids |= cls.company
        cls.env = cls.env(
            context=dict(cls.env.context, allowed_company_ids=[cls.company.id], lang="en_US")
        )
        cls.env["account.chart.template"].try_loading(
            "tr", company=cls.company, install_demo=False
        )

        # Complete e-Defter taxpayer & SMMM profile
        cls.smmm = cls.env["res.partner"].create(
            {
                "name": "SMMM Ayse Demir",
                "street": "Istiklal Cad. No: 42/8",
                "city": "Istanbul",
                "zip": "34430",
                "country_id": cls.tr_country.id,
                "phone": "02123334455",
                "email": "smmm@anadolumakine.test",
            }
        )
        cls.company.partner_id.write(
            {
                "vat": "1234567890",
                "street": "Buyukdere Cad. No: 120/5",
                "city": "Istanbul",
                "zip": "34394",
                "country_id": cls.tr_country.id,
                "phone": "02125551234",
                "email": "muhasebe@anadolumakine.test",
                "website": "https://www.anadolumakine.test",
            }
        )
        cls.company.write(
            {
                "tr_edefter_nace_code": "62.01.01",
                "tr_edefter_building_no": "120/5",
                "tr_edefter_accountant_partner_id": cls.smmm.id,
                "tr_edefter_accountant_contract": "SMMM Sozlesmesi, 2025-01-01, M202501",
                "tr_edefter_creator_name": "Ayse Demir",
                "tr_edefter_software_vkn": "1234567890",
                "tr_edefter_software_vendor": "Complete",
                "tr_edefter_include_tax_detail": True,
            }
        )

        # Partners
        cls.customer_tr = cls.env["res.partner"].create(
            {
                "name": "Marmara Sanayi Ltd. Sti.",
                "vat": "9876543217",
                "country_id": cls.tr_country.id,
                "street": "Ataturk Bulvari No: 10",
                "city": "Istanbul",
                "is_company": True,
            }
        )
        cls.customer_export = cls.env["res.partner"].create(
            {
                "name": "Nordic Robotics GmbH",
                "vat": "DE123456788",
                "country_id": cls.env.ref("base.de").id,
                "city": "Munich",
                "is_company": True,
            }
        )
        cls.vendor_tr = cls.env["res.partner"].create(
            {
                "name": "Ege Tedarik A.S.",
                "vat": "1122334455",
                "country_id": cls.tr_country.id,
                "street": "Cumhuriyet Bulvari No: 22",
                "city": "Izmir",
                "is_company": True,
            }
        )
        cls.vendor_fx = cls.env["res.partner"].create(
            {
                "name": "Cloud Infrastructure Inc.",
                "country_id": cls.env.ref("base.us").id,
                "city": "Austin",
                "is_company": True,
            }
        )

        # Journals
        Journal = cls.env["account.journal"].with_company(cls.company)
        cls.sale_journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        cls.purchase_journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "purchase")], limit=1
        )
        cls.misc_journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "general")], limit=1
        )
        cls.bank_journal = Journal.search(
            [("company_id", "=", cls.company.id), ("type", "=", "bank")], limit=1
        )
        cls.bank_account = cls.bank_journal.default_account_id

        # Seed deterministic USD Community rates + TCMB bulletins (no network)
        cls.env["res.currency.rate"].search(
            [("company_id", "=", cls.company.id), ("currency_id", "=", cls.usd_currency.id)]
        ).unlink()
        for doc_day, lira_per_usd in (
            (date(2025, 1, 1), 35.0),
            (date(2025, 6, 15), 38.0),
            (date(2025, 12, 31), 40.0),
        ):
            cls.env["res.currency.rate"].create(
                {
                    "name": doc_day - timedelta(days=1),
                    "currency_id": cls.usd_currency.id,
                    "company_id": cls.company.id,
                    "rate": 1.0 / lira_per_usd,
                }
            )
        for bul_day, forex, banknote in (
            (date(2025, 6, 14), 38.0, 37.9),
            (date(2025, 12, 31), 40.0, 39.8),
        ):
            existing = cls.env["l10n.tr.tcmb.bulletin"].search([("date", "=", bul_day)], limit=1)
            if not existing:
                cls.env["l10n.tr.tcmb.bulletin"].create(
                    {
                        "date": bul_day,
                        "bulletin_number": f"2025/{bul_day.strftime('%m%d')}",
                        "rate_ids": [
                            Command.create(
                                {
                                    "currency_id": cls.usd_currency.id,
                                    "unit": 1,
                                    "forex_buying": forex,
                                    "forex_selling": forex + 0.1,
                                    "banknote_buying": banknote,
                                    "banknote_selling": banknote + 0.2,
                                }
                            )
                        ],
                    }
                )

    # -- helpers -------------------------------------------------------------------------------

    def _account(self, prefix: str):
        accounts = (
            self.env["account.account"]
            .with_company(self.company)
            .search(
                [
                    ("company_ids", "parent_of", self.company.id),
                    ("code", "=like", f"{prefix}%"),
                ]
            )
        )
        self.assertTrue(accounts, f"Account with prefix {prefix!r} not found")
        return accounts.sorted(lambda a: (len(a.code), a.code))[0]

    def _tr_tax(self, xmlid_suffix: str):
        tax = (
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref(xmlid_suffix, raise_if_not_found=False)
        )
        self.assertTrue(tax, f"Expected l10n_tr tax {xmlid_suffix!r}")
        return tax

    def _post_invoice(
        self, move_type, partner, inv_date, lines_spec, currency=None, ref=False
    ):
        journal = self.sale_journal if move_type.startswith("out_") else self.purchase_journal
        move = self.env["account.move"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "move_type": move_type,
                "journal_id": journal.id,
                "partner_id": partner.id,
                "invoice_date": inv_date,
                "date": inv_date,
                "currency_id": (currency or self.try_currency).id,
                "ref": ref,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": desc,
                            "account_id": acct.id,
                            "quantity": 1.0,
                            "price_unit": amount,
                            "tax_ids": [Command.set([t.id for t in taxes])],
                        }
                    )
                    for desc, acct, amount, taxes in lines_spec
                ],
            }
        )
        move.action_post()
        return move

    def _balance(self, prefix: str, date_to="2025-12-31", date_from=None):
        domain = [
            ("company_id", "=", self.company.id),
            ("parent_state", "=", "posted"),
            ("date", "<=", date_to),
        ]
        if date_from:
            domain.append(("date", ">=", date_from))
        lines = self.env["account.move.line"].search(domain)
        return round(
            sum(
                ln.balance
                for ln in lines
                if ln.account_id.with_company(self.company).code.startswith(prefix)
            ),
            2,
        )

    def _statement_current(self, statement: str, date_end: date):
        wizard = self.env["complete.tr.statement.run"].create(
            {"statement": statement, "company_id": self.company.id, "date_end": date_end}
        )
        matrix = wizard._tr_instance()._compute_matrix()
        out = {}
        for row in matrix.iter_rows():
            if row.account_id:
                continue
            cells = list(row.iter_cells())
            val = cells[1].val if len(cells) > 1 and cells[1] else None
            out[row.kpi.name] = round(val, 2) if isinstance(val, int | float) else None
        return out

    # -- main 12-stage annual lifecycle test ---------------------------------------------------

    def test_full_fiscal_year_turkish_company_flow(self):
        acc_500 = self._account("500")
        acc_600 = self._account("600")
        acc_601 = self._account("601")
        acc_770 = self._account("770")
        acc_335 = self._account("335")
        acc_360 = self._account("360")
        acc_361 = self._account("361")

        # ------------------------------------------------------------------
        # Stage 1: Verify TCMB bulletin lookup (complete_l10n_tr_rates)
        # ------------------------------------------------------------------
        tcmb_dec31 = self.env["l10n.tr.tcmb.rate"]._tr_lira_per_unit(
            self.usd_currency, date(2025, 12, 31), "forex_buying"
        )
        self.assertAlmostEqual(tcmb_dec31, 40.0, places=4)

        # ------------------------------------------------------------------
        # Stage 2 (Jan 2025): Capital injection + domestic purchase/sale + KDV-1
        # ------------------------------------------------------------------
        cap_move = self.env["account.move"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "move_type": "entry",
                "journal_id": self.misc_journal.id,
                "date": date(2025, 1, 2),
                "ref": "SERMAYE-2025",
                "tr_edefter_doc_type": "other",
                "tr_edefter_doc_type_desc": "Sermaye Odeme Dekontu",
                "line_ids": [
                    Command.create(
                        {"name": "Sermaye banka tahsili", "account_id": self.bank_account.id,
                         "debit": 500000.0}
                    ),
                    Command.create(
                        {"name": "Odenmis sermaye", "account_id": acc_500.id, "credit": 500000.0}
                    ),
                ],
            }
        )
        cap_move.action_post()

        self._post_invoice(
            "in_invoice",
            self.vendor_tr,
            date(2025, 1, 15),
            [("Altyapi ve ofis gideri", acc_770, 100000.0, [self._tr_tax("tr_p_20")])],
            ref="ALI2025000001",
        )
        self._post_invoice(
            "out_invoice",
            self.customer_tr,
            date(2025, 1, 20),
            [("Yazilim lisans satisi", acc_600, 40000.0, [self._tr_tax("tr_s_20")])],
            ref="SAT2025000001",
        )

        # Jan 2025 KDV-1: 8,000 calculated vs 20,000 deductible -> 12,000 carry-forward
        kdv1_jan = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv1",
                "year": 2025,
                "month": "1",
            }
        )
        kdv1_jan.action_compute()
        self.assertAlmostEqual(kdv1_jan.calculated_vat, 8000.0, places=2)
        self.assertAlmostEqual(kdv1_jan.total_deductible_vat, 20000.0, places=2)
        self.assertAlmostEqual(kdv1_jan.payable_tax, 0.0, places=2)
        self.assertAlmostEqual(kdv1_jan.carried_forward_vat, 12000.0, places=2)
        kdv1_jan.action_confirm()
        self.assertTrue(kdv1_jan.xsd_valid, kdv1_jan.xsd_validation_log)

        # ------------------------------------------------------------------
        # Stage 3 (Feb 2025): Domestic + Export 0% + 5/10 WH bill -> KDV-1 & KDV-2
        # ------------------------------------------------------------------
        self._post_invoice(
            "out_invoice",
            self.customer_tr,
            date(2025, 2, 10),
            [
                ("Yurtici proje teslimi", acc_600, 120000.0, [self._tr_tax("tr_s_20")]),
                ("Ihracat hizmet teslimi", acc_601, 50000.0, [self._tr_tax("tr_s_0_ex")]),
            ],
            ref="SAT2025000002",
        )
        self._post_invoice(
            "in_invoice",
            self.vendor_tr,
            date(2025, 2, 15),
            [
                (
                    "Tevkifatli bakim hizmeti 5/10",
                    acc_770,
                    20000.0,
                    [self._tr_tax("tr_p_vat_wh_20_5_10")],
                )
            ],
            ref="ALI2025000002",
        )

        kdv1_feb = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv1",
                "year": 2025,
                "month": "2",
            }
        )
        kdv1_feb.action_compute()
        self.assertAlmostEqual(kdv1_feb.previous_period_carried_vat, 12000.0, places=2)
        self.assertAlmostEqual(kdv1_feb.calculated_vat, 24000.0, places=2)
        self.assertAlmostEqual(kdv1_feb.exempt_deliveries, 50000.0, places=2)
        self.assertAlmostEqual(kdv1_feb.total_deductible_vat, 16000.0, places=2)
        self.assertAlmostEqual(kdv1_feb.payable_tax, 8000.0, places=2)
        self.assertAlmostEqual(kdv1_feb.carried_forward_vat, 0.0, places=2)
        kdv1_feb.action_confirm()
        self.assertTrue(kdv1_feb.xsd_valid, kdv1_feb.xsd_validation_log)

        kdv2_feb = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "kdv2",
                "year": 2025,
                "month": "2",
            }
        )
        kdv2_feb.action_compute()
        self.assertAlmostEqual(kdv2_feb.total_base, 20000.0, places=2)
        self.assertAlmostEqual(kdv2_feb.payable_tax, 2000.0, places=2)
        kdv2_feb.action_confirm()
        self.assertTrue(kdv2_feb.xsd_valid, kdv2_feb.xsd_validation_log)

        # ------------------------------------------------------------------
        # Stage 4 (Mar-Apr 2025): Customer & issued cheques (complete_l10n_tr_cheques)
        # ------------------------------------------------------------------
        cust_chq = self.env["complete.tr.cheque"].create(
            {
                "name": "CHQ-2025-001",
                "amount": 60000.0,
                "due_date": date(2025, 4, 20),
                "kind": "cheque",
                "direction": "received",
                "bank_name": "Is Bankasi",
                "company_id": self.company.id,
                "currency_id": self.try_currency.id,
            }
        )
        for op, day, extra in (
            ("receive", date(2025, 3, 10), {"partner_id": self.customer_tr.id}),
            ("send_collection", date(2025, 4, 10), {"journal_id": self.bank_journal.id}),
            ("collect_bank", date(2025, 4, 20), {"journal_id": self.bank_journal.id}),
        ):
            b = self.env["complete.tr.cheque.bordro"].create(
                {
                    "operation": op,
                    "date": day,
                    "company_id": self.company.id,
                    "document_ids": [Command.set(cust_chq.ids)],
                    **extra,
                }
            )
            b.action_tr_post()
        self.assertEqual(cust_chq.state, "collected")

        own_chq = self.env["complete.tr.cheque"].create(
            {
                "name": "OWN-2025-001",
                "amount": 25000.0,
                "due_date": date(2025, 4, 25),
                "kind": "cheque",
                "direction": "issued",
                "bank_name": "Is Bankasi",
                "company_id": self.company.id,
                "currency_id": self.try_currency.id,
            }
        )
        for op, day, extra in (
            ("give", date(2025, 3, 20), {"partner_id": self.vendor_tr.id}),
            ("pay", date(2025, 4, 25), {"journal_id": self.bank_journal.id}),
        ):
            b = self.env["complete.tr.cheque.bordro"].create(
                {
                    "operation": op,
                    "date": day,
                    "company_id": self.company.id,
                    "document_ids": [Command.set(own_chq.ids)],
                    **extra,
                }
            )
            b.action_tr_post()
        self.assertEqual(own_chq.state, "paid")
        self.assertAlmostEqual(self._balance("101", "2025-04-30"), 0.0, places=2)
        self.assertAlmostEqual(self._balance("103", "2025-04-30"), 0.0, places=2)

        # ------------------------------------------------------------------
        # Stage 5 (May 2025): Türkiye Bordro + MUHSGK_22 XSD + GL accrual
        # ------------------------------------------------------------------
        structure = self.env.ref("complete_l10n_tr_payroll.structure_tr_standard")
        batch = self.env["hr.payslip.run"].create(
            {
                "name": "Mayis 2025 Bordrosu",
                "date_start": date(2025, 5, 1),
                "date_end": date(2025, 5, 31),
                "structure_id": structure.id,
                "company_id": self.company.id,
            }
        )
        slips = self.env["hr.payslip"]
        for emp_name, wage, mcode in (
            ("Asgari Ucretli Personel", 26005.50, "011"),
            ("Kidemli Yazilim Muhendisi", 90000.00, "012"),
        ):
            emp = self.env["hr.employee"].create(
                {"name": emp_name, "company_id": self.company.id}
            )
            ver = emp.version_ids[:1] or self.env["hr.version"].create(
                {"name": f"{emp_name} Sozlesme", "employee_id": emp.id,
                 "company_id": self.company.id}
            )
            ver.write(
                {
                    "date_version": date(2025, 1, 1),
                    "contract_date_start": date(2025, 1, 1),
                    "wage": wage,
                    "structure_type_id": structure.type_id.id,
                    "tr_worker_type": "normal",
                    "tr_apply_5510_incentive": True,
                    "tr_muhsgk_code": mcode,
                }
            )
            slip = self.env["hr.payslip"].create(
                {
                    "name": f"{emp_name} 2025-05",
                    "employee_id": emp.id,
                    "version_id": ver.id,
                    "struct_id": structure.id,
                    "date_from": date(2025, 5, 1),
                    "date_to": date(2025, 5, 31),
                    "company_id": self.company.id,
                    "payslip_run_id": batch.id,
                }
            )
            slip.compute_sheet()
            slips |= slip

        # Verify minimum wage zero GV/DV and exact net wage
        min_lines = {ln.code: round(ln.total, 2) for ln in slips[0].line_ids}
        self.assertAlmostEqual(min_lines["TR_GV_ODENECEK"], 0.0, places=2)
        self.assertAlmostEqual(min_lines["TR_DV_ODENECEK"], 0.0, places=2)
        self.assertAlmostEqual(min_lines["TR_NET"], 22104.67, places=2)

        # Bridge payroll batch -> MUHSGK_22 GİB XML
        batch.action_populate_muhsgk_declaration()
        muhsgk = batch.tr_declaration_id
        self.assertTrue(muhsgk)
        self.assertAlmostEqual(muhsgk.total_base, 116005.50, places=2)
        muhsgk.action_confirm()
        self.assertTrue(muhsgk.xsd_valid, muhsgk.xsd_validation_log)

        # Post May 2025 payroll accrual to GL (770 / 335, 360, 361)
        payroll_cost = round(
            sum(
                ln.total
                for s in slips
                for ln in s.line_ids
                if ln.code == "TR_TOPLAM_MALIYET"
            ),
            2,
        )
        payroll_net = round(
            sum(ln.total for s in slips for ln in s.line_ids if ln.code == "TR_NET"), 2
        )
        payroll_taxes = round(
            sum(
                abs(ln.total)
                for s in slips
                for ln in s.line_ids
                if ln.code in ("TR_GV_ODENECEK", "TR_DV_ODENECEK")
            ),
            2,
        )
        payroll_sgk = round(payroll_cost - payroll_net - payroll_taxes, 2)
        self.assertGreater(payroll_cost, 116005.50)
        self.assertGreater(payroll_sgk, 0.0)

        payroll_move = self.env["account.move"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "move_type": "entry",
                "journal_id": self.misc_journal.id,
                "date": date(2025, 5, 31),
                "ref": "BORDRO-2025-05",
                "tr_edefter_doc_type": "other",
                "tr_edefter_doc_type_desc": "Ucret Bordrosu Tahakkuku",
                "line_ids": [
                    Command.create(
                        {"name": "Mayis 2025 personel gideri", "account_id": acc_770.id,
                         "debit": payroll_cost}
                    ),
                    Command.create(
                        {"name": "Personele net ucret borcu", "account_id": acc_335.id,
                         "credit": payroll_net}
                    ),
                    Command.create(
                        {"name": "Odenecek GV ve DV", "account_id": acc_360.id,
                         "credit": payroll_taxes}
                    ),
                    Command.create(
                        {"name": "Odenecek SGK primleri", "account_id": acc_361.id,
                         "credit": payroll_sgk}
                    ),
                ],
            }
        )
        payroll_move.action_post()

        # ------------------------------------------------------------------
        # Stage 6 (Jun & Aug 2025): Open USD export/import + DAMGA_5 stamp tax
        # ------------------------------------------------------------------
        # 10,000 USD export receivable @ 38.00 = 380,000 TRY (open at year-end)
        self._post_invoice(
            "out_invoice",
            self.customer_export,
            date(2025, 6, 15),
            [("USD Software Export", acc_601, 10000.0, [self._tr_tax("tr_s_0_ex")])],
            currency=self.usd_currency,
            ref="EXP2025000001",
        )
        # 2,000 USD cloud bill @ 38.00 = 76,000 TRY (open at year-end)
        self._post_invoice(
            "in_invoice",
            self.vendor_fx,
            date(2025, 6, 20),
            [("USD Cloud Hosting", acc_770, 2000.0, [])],
            currency=self.usd_currency,
            ref="CLD2025000001",
        )
        # Contract invoice with 0.948% Stamp Tax (100,000 * 0.948% = 948.00 TRY)
        self._post_invoice(
            "out_invoice",
            self.customer_tr,
            date(2025, 8, 10),
            [("Yillik Bakim Sozlesmesi", acc_600, 100000.0, [self._tr_tax("tr_s_st_0948")])],
            ref="SOZ2025000001",
        )
        damga_aug = self.env["complete.tr.declaration"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "declaration_type": "damga",
                "year": 2025,
                "month": "8",
            }
        )
        damga_aug.action_compute()
        self.assertAlmostEqual(damga_aug.payable_stamp_tax, 948.0, places=2)
        damga_aug.action_confirm()
        self.assertTrue(damga_aug.xsd_valid, damga_aug.xsd_validation_log)

        # ------------------------------------------------------------------
        # Stage 7 (Dec 31, 2025): VUK 280 FX Revaluation (complete_l10n_tr_revaluation)
        # ------------------------------------------------------------------
        reval = self.env["complete.tr.revaluation"].with_company(self.company).create(
            {"date": date(2025, 12, 31), "company_id": self.company.id}
        )
        reval.action_tr_compute()
        reval.action_tr_create_entry()
        reval.action_tr_post()
        self.assertEqual(reval.state, "posted")
        # 10,000 USD * (40 - 38) = +20,000 FX gain on 646; 2,000 USD * (40 - 38) = 4,000 loss on 656
        self.assertAlmostEqual(self._balance("646"), -20000.0, places=2)
        self.assertAlmostEqual(self._balance("656"), 4000.0, places=2)

        # Exact mathematical profit expectations before closing
        expected_sales_600 = 260000.0  # 40k + 120k + 100k
        expected_sales_601 = 430000.0  # 50k + 380k
        expected_expenses_770 = round(100000.0 + 20000.0 + payroll_cost + 76000.0, 2)
        expected_pretax = round(
            expected_sales_600 + expected_sales_601 + 20000.0 - expected_expenses_770 - 4000.0, 2
        )
        expected_tax_prov = round(expected_pretax * 0.25, 2)
        expected_net_profit = round(expected_pretax - expected_tax_prov, 2)

        # ------------------------------------------------------------------
        # Stage 8 (Dec 31 -> Jan 1): 6-Step Turkish Year-End Closing
        # ------------------------------------------------------------------
        closing = self.env["account.fiscalyear.closing"]._tr_open_year(2025, self.company)
        closing.write({"tr_tax_provision": expected_tax_prov})

        steps_by_name = {s.tr_step: s for s in closing.move_config_ids}
        self.assertEqual(
            closing.move_config_ids.sorted("sequence").mapped("tr_step"),
            ["reflect", "result", "tax", "transfer", "closing", "opening"],
        )

        # Run steps 1..4 (reflect, result, tax, transfer) and check intermediate invariants
        for step_name in ("reflect", "result", "tax", "transfer"):
            step = steps_by_name[step_name]
            step.action_tr_generate()
            if step.tr_state == "draft":
                step.action_tr_post()
            if step_name == "reflect":
                self.assertAlmostEqual(self._balance("7"), 0.0, places=2)
                self.assertAlmostEqual(self._balance("632"), expected_expenses_770, places=2)
            elif step_name == "result":
                self.assertAlmostEqual(self._balance("690"), -expected_pretax, places=2)
            elif step_name == "tax":
                self.assertAlmostEqual(self._balance("370"), -expected_tax_prov, places=2)
                self.assertAlmostEqual(self._balance("692"), -expected_net_profit, places=2)
            elif step_name == "transfer":
                self.assertAlmostEqual(self._balance("590"), -expected_net_profit, places=2)
                self.assertAlmostEqual(self._balance("6"), 0.0, places=2)
                self.assertAlmostEqual(self._balance("7"), 0.0, places=2)

        # Capture MSUGT statements BEFORE final Kapanis Kaydi
        bs_before_close = self._statement_current("balance", date(2025, 12, 31))
        is_before_close = self._statement_current("income", date(2025, 12, 31))

        # Run steps 5 & 6: Kapanis Kaydi (2025-12-31) and Acilis Kaydi (2026-01-01)
        for step_name in ("closing", "opening"):
            step = steps_by_name[step_name]
            step.action_tr_generate()
            if step.tr_state == "draft":
                step.action_tr_post()

        self.assertEqual(steps_by_name["closing"].move_id.date, date(2025, 12, 31))
        self.assertEqual(steps_by_name["opening"].move_id.date, date(2026, 1, 1))
        # Post-closing 2025 balances must be 0.00 across every class 1..7
        for cls_digit in "1234567":
            self.assertAlmostEqual(self._balance(cls_digit, "2025-12-31"), 0.0, places=2)
        # 2026 opening balances carry capital, tax provision, and net profit cleanly
        self.assertAlmostEqual(
            self._balance("500", "2026-01-01", "2026-01-01"), -500000.0, places=2
        )
        self.assertAlmostEqual(
            self._balance("370", "2026-01-01", "2026-01-01"), -expected_tax_prov, places=2
        )
        self.assertAlmostEqual(
            self._balance("590", "2026-01-01", "2026-01-01"), -expected_net_profit, places=2
        )

        # ------------------------------------------------------------------
        # Stage 9: MSUGT Official Statements (complete_l10n_tr_statements)
        # Both Balance Sheet and Income Statement stay identical after closing!
        # ------------------------------------------------------------------
        bs_after = self._statement_current("balance", date(2025, 12, 31))
        is_after = self._statement_current("income", date(2025, 12, 31))
        self.assertEqual(bs_after, bs_before_close)
        self.assertEqual(is_after, is_before_close)

        # Income Statement exact lines
        self.assertAlmostEqual(is_after["a600"], expected_sales_600, places=2)
        self.assertAlmostEqual(is_after["a601"], expected_sales_601, places=2)
        self.assertAlmostEqual(is_after["net_sales"], 690000.0, places=2)
        self.assertAlmostEqual(is_after["a632"], -expected_expenses_770, places=2)
        self.assertAlmostEqual(is_after["a646"], 20000.0, places=2)
        self.assertAlmostEqual(is_after["a656"], -4000.0, places=2)
        self.assertAlmostEqual(is_after["period_profit"], expected_pretax, places=2)
        self.assertAlmostEqual(is_after["g69"], -expected_tax_prov, places=2)
        self.assertAlmostEqual(is_after["net_profit"], expected_net_profit, places=2)

        # Balance Sheet exact lines and Assets == Liabilities + Equity
        self.assertAlmostEqual(bs_after["a500"], 500000.0, places=2)
        self.assertAlmostEqual(bs_after["a370"], expected_tax_prov, places=2)
        self.assertAlmostEqual(bs_after["a590"], expected_net_profit, places=2)
        self.assertAlmostEqual(bs_after["total_assets"], bs_after["total_liabs"], places=2)
        self.assertIsNone(bs_after["check"])

        # ------------------------------------------------------------------
        # Stage 10: Official Legal Books (Yevmiye, Defter-i Kebir, Mizan)
        # ------------------------------------------------------------------
        def _book(kind, d_from, d_to, **kw):
            return self.env["complete.tr.book.wizard"].create(
                {
                    "book": kind,
                    "company_id": self.company.id,
                    "date_from": d_from,
                    "date_to": d_to,
                    **kw,
                }
            )

        yevmiye_2025 = _book("journal", date(2025, 1, 1), date(2025, 12, 31))._tr_journal_data()
        kebir_2025 = _book("ledger", date(2025, 1, 1), date(2025, 12, 31))._tr_ledger_data()
        mizan_2025 = _book(
            "trial", date(2025, 1, 1), date(2025, 12, 31), trial_level="both"
        )._tr_trial_data()

        entry_nums = [e["number"] for e in yevmiye_2025["entries"]]
        self.assertEqual(entry_nums, list(range(1, len(entry_nums) + 1)))
        self.assertGreaterEqual(len(entry_nums), 18)
        self.assertAlmostEqual(yevmiye_2025["debit"], yevmiye_2025["credit"], places=2)
        self.assertAlmostEqual(kebir_2025["debit"], yevmiye_2025["debit"], places=2)
        self.assertAlmostEqual(kebir_2025["credit"], yevmiye_2025["credit"], places=2)
        self.assertAlmostEqual(mizan_2025["totals"]["debit"], yevmiye_2025["debit"], places=2)
        self.assertAlmostEqual(mizan_2025["totals"]["credit"], yevmiye_2025["credit"], places=2)
        self.assertAlmostEqual(mizan_2025["totals"]["debit_balance"], 0.0, places=2)
        self.assertAlmostEqual(mizan_2025["totals"]["credit_balance"], 0.0, places=2)

        # 2026-01 trial balance carries opening balances cleanly with zero duplication
        for mode in ("year", "all"):
            mizan_2026 = _book(
                "trial",
                date(2026, 1, 1),
                date(2026, 1, 31),
                trial_level="detail",
                opening_mode=mode,
            )._tr_trial_data()
            self.assertAlmostEqual(
                mizan_2026["totals"]["debit_balance"],
                mizan_2026["totals"]["credit_balance"],
                places=2,
            )
            self.assertGreater(mizan_2026["totals"]["debit_balance"], 500000.0)

        # ------------------------------------------------------------------
        # Stage 11: GİB e-Defter XBRL-GL for Dec 2025 (reval + closing moves)
        #           and Jan 2026 (opening move resets madde no to 1)
        # ------------------------------------------------------------------
        edefter_dec = self.env["complete.tr.edefter"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "year": 2025,
                "month": "12",
                "creation_date": date(2026, 4, 15),
            }
        )
        edefter_dec.action_generate()
        edefter_dec.action_validate()
        self.assertEqual(edefter_dec.state, "validated")
        self.assertTrue(edefter_dec.validation_ok, edefter_dec.validation_log)
        self.assertGreaterEqual(edefter_dec.entry_count, 6)  # reval + 5 year-end closing moves
        self.assertAlmostEqual(edefter_dec.total_debit, edefter_dec.total_credit, places=2)
        # Base64-encoded canonical SHA-256 digest (32 bytes -> 44 base64 chars)
        self.assertEqual(len(edefter_dec.yevmiye_sha256 or ""), 44)
        self.assertEqual(len(edefter_dec.kebir_sha256 or ""), 44)

        # Verify all 5 XML documents pass direct offline XSD + Schematron
        for doc_kind, xml_field, fname_field in (
            ("Y", "yevmiye_xml", "yevmiye_filename"),
            ("K", "kebir_xml", "kebir_filename"),
            ("YB", "yevmiye_berat_xml", "yevmiye_berat_filename"),
            ("KB", "kebir_berat_xml", "kebir_berat_filename"),
            ("DR", "defter_raporu_xml", "defter_raporu_filename"),
        ):
            xml_bytes = bytes(edefter_dec[xml_field])
            xsd_errors = validate_edefter_xml(xml_bytes)
            self.assertEqual(xsd_errors, [], f"Dec 2025 {doc_kind} XSD failed: {xsd_errors}")
            sch_errors = check_edefter_schematron(xml_bytes, doc_kind, edefter_dec[fname_field])
            self.assertEqual(sch_errors, [], f"Dec 2025 {doc_kind} Schematron: {sch_errors}")

        # Verify GİB bundle ZIP contains 5 single-XML ZIP archives
        with zipfile.ZipFile(io.BytesIO(bytes(edefter_dec.bundle_zip))) as outer_zf:
            inner_zips = outer_zf.namelist()
            self.assertEqual(len(inner_zips), 5)
            for inner_name in inner_zips:
                self.assertTrue(inner_name.endswith(".zip"))
                with zipfile.ZipFile(io.BytesIO(outer_zf.read(inner_name))) as inner_zf:
                    self.assertEqual(len(inner_zf.namelist()), 1)

        edefter_dec.action_lock_period()
        self.assertEqual(edefter_dec.state, "locked")

        # Jan 2026 e-Defter starts fresh at entry number 1 with the 2026-01-01 Opening Entry
        edefter_jan26 = self.env["complete.tr.edefter"].with_company(self.company).create(
            {
                "company_id": self.company.id,
                "year": 2026,
                "month": "01",
                "creation_date": date(2026, 4, 15),
            }
        )
        edefter_jan26.action_generate()
        edefter_jan26.action_validate()
        self.assertEqual(edefter_jan26.state, "validated")
        self.assertTrue(edefter_jan26.validation_ok, edefter_jan26.validation_log)
        self.assertEqual(edefter_jan26.entry_count, 1)

        jan26_root = etree.fromstring(bytes(edefter_jan26.yevmiye_xml))
        entry_counters = jan26_root.xpath(
            "//gl-cor:entryNumberCounter/text()", namespaces=NSMAP_XPATH
        )
        self.assertEqual(entry_counters, ["1"])
