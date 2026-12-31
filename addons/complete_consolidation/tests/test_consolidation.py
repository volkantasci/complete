# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import date

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestMultiCompanyConsolidation(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.eur = cls.env.ref("base.EUR")
        cls.usd = cls.env.ref("base.USD")
        cls.eur.active = True
        cls.usd.active = True

        cls.parent_co = cls.env["res.company"].create(
            {
                "name": "EuroHoldings Test BV",
                "currency_id": cls.eur.id,
                "country_id": cls.env.ref("base.be").id,
            }
        )
        cls.sub_co = cls.env["res.company"].create(
            {
                "name": "Atlantic Test Inc",
                "currency_id": cls.usd.id,
                "country_id": cls.env.ref("base.us").id,
            }
        )
        cls.env.user.company_ids = [(4, cls.parent_co.id), (4, cls.sub_co.id)]
        cls.env.ref("base.user_admin").sudo().company_ids = [
            (4, cls.parent_co.id),
            (4, cls.sub_co.id),
        ]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.parent_co, install_demo=False
        )
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.sub_co, install_demo=False
        )
        cls.parent_co.sudo().write({"currency_id": cls.eur.id})
        cls.sub_co.sudo().write({"currency_id": cls.usd.id})

        # Distinct monthly USD rates on parent (EUR base): 1.05 Jan 1, 1.12 Jun 1, 1.25 Dec 1
        cls.env["res.currency.rate"].sudo().search(
            [("currency_id", "=", cls.usd.id), ("company_id", "=", cls.parent_co.id)]
        ).unlink()
        cls.env["res.currency.rate"].sudo().create(
            [
                {
                    "name": date(2026, 1, 1),
                    "currency_id": cls.usd.id,
                    "company_id": cls.parent_co.id,
                    "rate": 1.05,
                },
                {
                    "name": date(2026, 6, 1),
                    "currency_id": cls.usd.id,
                    "company_id": cls.parent_co.id,
                    "rate": 1.12,
                },
                {
                    "name": date(2026, 12, 1),
                    "currency_id": cls.usd.id,
                    "company_id": cls.parent_co.id,
                    "rate": 1.25,
                },
            ]
        )

        cls.ldg_operating = cls.env["account.journal.group"].create(
            {"name": "Test Operating", "sequence": 1}
        )
        cls.ldg_elim = cls.env["account.journal.group"].create(
            {"name": "Test Eliminations", "sequence": 2}
        )

        cls.parent_misc = (
            cls.env["account.journal"]
            .with_company(cls.parent_co)
            .create(
                {
                    "name": "Parent Ops",
                    "type": "general",
                    "code": "POPS",
                    "company_id": cls.parent_co.id,
                    "journal_group_id": cls.ldg_operating.id,
                }
            )
        )
        cls.sub_misc = (
            cls.env["account.journal"]
            .with_company(cls.sub_co)
            .create(
                {
                    "name": "Sub Ops",
                    "type": "general",
                    "code": "SOPS",
                    "company_id": cls.sub_co.id,
                    "journal_group_id": cls.ldg_operating.id,
                }
            )
        )
        cls.elim_journal = (
            cls.env["account.journal"]
            .with_company(cls.parent_co)
            .create(
                {
                    "name": "Consolidation Eliminations",
                    "type": "general",
                    "code": "ELIM",
                    "company_id": cls.parent_co.id,
                    "journal_group_id": cls.ldg_elim.id,
                }
            )
        )

        # Resolve accounts per type in each company
        def _acc(co, atype):
            return (
                cls.env["account.account"]
                .with_company(co)
                .search([("company_ids", "in", co.id), ("account_type", "=", atype)], limit=1)
            )

        cls.p_cash = _acc(cls.parent_co, "asset_cash")
        cls.p_recv = _acc(cls.parent_co, "asset_receivable")
        cls.p_pay = _acc(cls.parent_co, "liability_payable")
        cls.p_eq = _acc(cls.parent_co, "equity")
        cls.p_inc = _acc(cls.parent_co, "income")
        cls.p_exp = _acc(cls.parent_co, "expense")

        cls.s_cash = _acc(cls.sub_co, "asset_cash")
        cls.s_recv = _acc(cls.sub_co, "asset_receivable")
        cls.s_pay = _acc(cls.sub_co, "liability_payable")
        cls.s_eq = _acc(cls.sub_co, "equity")
        cls.s_inc = _acc(cls.sub_co, "income")
        cls.s_exp = _acc(cls.sub_co, "expense")

        # Dedicated subsidiary-only account code with no counterpart in parent (A2)
        cls.s_unique_exp = (
            cls.env["account.account"]
            .with_company(cls.sub_co)
            .create(
                {
                    "name": "US Regional Compliance Fee",
                    "code": "699555",
                    "account_type": "expense",
                    "company_ids": [(6, 0, [cls.sub_co.id])],
                }
            )
        )

        # Post entries in Parent (EUR)
        cls._post_move(
            cls.parent_co,
            cls.parent_misc,
            date(2026, 1, 15),
            [(cls.p_cash, 250000.0, 0.0), (cls.p_eq, 0.0, 250000.0)],
        )
        cls._post_move(
            cls.parent_co,
            cls.parent_misc,
            date(2026, 6, 15),
            [(cls.p_recv, 20000.0, 0.0), (cls.p_inc, 0.0, 20000.0)],  # intercompany fee revenue
        )
        # Post entries in Subsidiary (USD)
        cls._post_move(
            cls.sub_co,
            cls.sub_misc,
            date(2026, 1, 10),
            [(cls.s_cash, 105000.0, 0.0), (cls.s_eq, 0.0, 105000.0)],
        )
        cls._post_move(
            cls.sub_co,
            cls.sub_misc,
            date(2026, 6, 15),
            [
                (cls.s_cash, 50000.0, 0.0),
                (cls.s_inc, 0.0, 50000.0),
            ],
        )
        cls._post_move(
            cls.sub_co,
            cls.sub_misc,
            date(2026, 6, 20),
            [
                (cls.s_exp, 20000.0, 0.0),
                (cls.s_unique_exp, 5000.0, 0.0),
                (cls.s_pay, 0.0, 25000.0),
            ],
        )
        # Post balanced Elimination entry reversing 20,000 EUR intercompany fee & balance
        cls._post_move(
            cls.parent_co,
            cls.elim_journal,
            date(2026, 12, 1),
            [
                (cls.p_inc, 20000.0, 0.0),
                (cls.p_exp, 0.0, 20000.0),
                (cls.p_pay, 20000.0, 0.0),
                (cls.p_recv, 0.0, 20000.0),
            ],
        )

    @classmethod
    def _post_move(cls, company, journal, move_date, lines):
        move = (
            cls.env["account.move"]
            .with_company(company)
            .create(
                {
                    "journal_id": journal.id,
                    "date": move_date,
                    "company_id": company.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "account_id": acc.id,
                                "debit": deb,
                                "credit": cred,
                                "name": "Test line",
                            },
                        )
                        for acc, deb, cred in lines
                    ],
                }
            )
        )
        move.action_post()
        return move

    def _multi_env(self):
        return self.env(
            context={
                **self.env.context,
                "allowed_company_ids": [self.parent_co.id, self.sub_co.id],
            }
        )

    def test_01_cta_balance_sheet_equation_and_rates(self):
        """Scenario A1: Closing 1.25 BS, historical 1.05 equity, avg P&L, CTA balances."""
        env = self._multi_env()
        bs = env.ref("complete_consolidation.report_balance_sheet")
        hg_co = env.ref("complete_consolidation.horizontal_group_company")
        payload = bs.get_report_information(
            {
                "date": {"filter": "custom", "date_from": "2026-01-01", "date_to": "2026-12-07"},
                "selected_horizontal_group_id": hg_co.id,
                "currency_translation": "cta",
            }
        )
        self.assertTrue(payload["options"]["consolidation"])
        by_id = {ln["id"]: ln for ln in payload["lines"]}
        # Columns: [Atlantic Test Inc, EuroHoldings Test BV, Total]
        sub_idx = next(
            i for i, h in enumerate(payload["column_headers"]) if h["label"] == "Atlantic Test Inc"
        )
        tot_idx = next(i for i, h in enumerate(payload["column_headers"]) if h["label"] == "Total")

        # Sub cash: 155,000 USD / 1.25 = 124,000.00 EUR
        self.assertAlmostEqual(by_id["bs_cash"]["raw_values"][sub_idx], 124000.0, places=1)
        # Sub payable: 25,000 USD / 1.25 = 20,000.00 EUR
        self.assertAlmostEqual(by_id["bs_pay"]["raw_values"][sub_idx], 20000.0, places=1)
        # Sub equity: 105,000 USD / 1.05 = 100,000.00 EUR (historical rate!)
        self.assertAlmostEqual(by_id["bs_eq"]["raw_values"][sub_idx], 100000.0, places=1)

        # Fundamental balance equation: Assets == Liabilities + Equity (including CTA)
        for col_i in (sub_idx, tot_idx):
            assets = by_id["tot_assets"]["raw_values"][col_i]
            liab_plus_eq = (
                by_id["tot_liab"]["raw_values"][col_i] + by_id["tot_equity"]["raw_values"][col_i]
            )
            self.assertAlmostEqual(assets, liab_plus_eq, places=1)

        # CTA warning banner shown
        self.assertTrue(any(w["id"] == "cta_notice" for w in payload["warnings"]))

    def test_02_code_merging_and_unmapped_subsidiary_preservation(self):
        """Scenario A2: Identical codes merge under parent; sub-only code 699555 preserved."""
        env = self._multi_env()
        tb = env.ref("complete_consolidation.report_trial_balance")
        payload = tb.get_report_information(
            {
                "date": {"filter": "custom", "date_from": "2026-12-01", "date_to": "2026-12-07"},
                "currency_translation": "cta",
            }
        )
        names = [ln["name"] for ln in payload["lines"]]
        # Subsidiary-only account 699555 must appear without losing balance
        self.assertTrue(any("699555" in n for n in names))
        # CTA line appears on multi-currency Trial Balance
        self.assertIn("Cumulative Translation Adjustments", names)
        # General Ledger also preserves 699555 and includes CTA
        gl = env.ref("complete_consolidation.report_general_ledger")
        gl_payload = gl.get_report_information(
            {"date": {"filter": "custom", "date_from": "2026-12-01", "date_to": "2026-12-07"}}
        )
        self.assertTrue(any("699555" in ln["name"] for ln in gl_payload["lines"]))
        self.assertTrue(any(ln["id"] == "gl_cta" for ln in gl_payload["lines"]))

    def test_03_horizontal_group_ledger_eliminations(self):
        """Scenario A3: Operating | Eliminations | Total nets 20,000 EUR elimination."""
        env = self._multi_env()
        rule_meta = env["account.report.horizontal.group.rule"].fields_get(["field_name"])
        sel_keys = {k for k, _lbl in rule_meta["field_name"]["selection"]}
        self.assertIn("company_id", sel_keys)
        self.assertIn("journal_group_id", sel_keys)
        pnl = env.ref("complete_consolidation.report_profit_and_loss")
        hg_ldg = env.ref("complete_consolidation.horizontal_group_ledger")
        payload = pnl.get_report_information(
            {
                "date": {"filter": "custom", "date_from": "2026-01-01", "date_to": "2026-12-31"},
                "selected_horizontal_group_id": hg_ldg.id,
            }
        )
        labels = [h["label"] for h in payload["column_headers"]]
        op_idx = labels.index("Test Operating")
        el_idx = labels.index("Test Eliminations")
        tot_idx = labels.index("Total")
        by_id = {ln["id"]: ln for ln in payload["lines"]}
        self.assertAlmostEqual(by_id["pl_rev"]["raw_values"][el_idx], -20000.0, places=2)
        self.assertAlmostEqual(by_id["pl_opex"]["raw_values"][el_idx], -20000.0, places=2)
        self.assertAlmostEqual(
            by_id["pl_rev"]["raw_values"][tot_idx],
            by_id["pl_rev"]["raw_values"][op_idx] - 20000.0,
            places=1,
        )

    def test_04_intercompany_invoice_to_bill_no_loop(self):
        """Scenario A4: Intercompany invoice creates draft mirror bill without loop."""
        purch_journal = (
            self.env["account.journal"]
            .with_company(self.sub_co)
            .search([("type", "=", "purchase"), ("company_id", "=", self.sub_co.id)], limit=1)
        )
        self.sub_co.write(
            {
                "intercompany_generate_bills_refund": True,
                "intercompany_document_state": "draft",
                "intercompany_purchase_journal_id": purch_journal.id,
            }
        )
        sale_journal = (
            self.env["account.journal"]
            .with_company(self.parent_co)
            .search([("type", "=", "sale"), ("company_id", "=", self.parent_co.id)], limit=1)
        )
        inv = (
            self.env["account.move"]
            .with_company(self.parent_co)
            .create(
                {
                    "move_type": "out_invoice",
                    "company_id": self.parent_co.id,
                    "journal_id": sale_journal.id,
                    "partner_id": self.sub_co.partner_id.id,
                    "currency_id": self.eur.id,
                    "invoice_date": date(2026, 12, 1),
                    "invoice_line_ids": [
                        (
                            0,
                            0,
                            {"name": "Q4 Management Fee", "quantity": 2.0, "price_unit": 10000.0},
                        )
                    ],
                }
            )
        )
        inv.action_post()

        mirror = (
            self.env["account.move"]
            .sudo()
            .search([("auto_invoice_id", "=", inv.id), ("company_id", "=", self.sub_co.id)])
        )
        self.assertEqual(len(mirror), 1)
        self.assertEqual(mirror.move_type, "in_invoice")
        self.assertEqual(mirror.state, "draft")
        self.assertTrue(mirror.auto_generated)
        self.assertEqual(mirror.journal_id, purch_journal)
        self.assertAlmostEqual(mirror.amount_untaxed, 20000.0, places=2)

        # Confirming mirror bill does NOT spawn a recursive document back in parent_co
        mirror.with_company(self.sub_co).action_post()
        back_docs = self.env["account.move"].sudo().search([("auto_invoice_id", "=", mirror.id)])
        self.assertFalse(back_docs)

    def test_05_xlsx_and_pdf_export_routes(self):
        """Export endpoints return valid XLSX and PDF responses."""
        self.authenticate("admin", "admin")
        bs = self.env.ref("complete_consolidation.report_balance_sheet")
        opts = json.dumps(
            {
                "date": {"filter": "custom", "date_from": "2026-01-01", "date_to": "2026-12-07"},
                "selected_company_ids": [self.parent_co.id, self.sub_co.id],
            }
        )
        r_xlsx = self.url_open(
            f"/complete_consolidation/export/xlsx?report_id={bs.id}&options={opts}"
        )
        self.assertEqual(r_xlsx.status_code, 200)
        self.assertTrue(r_xlsx.content[:2] == b"PK")  # ZIP/XLSX magic bytes
        r_pdf = self.url_open(
            f"/complete_consolidation/export/pdf?report_id={bs.id}&options={opts}"
        )
        self.assertEqual(r_pdf.status_code, 200)
        self.assertTrue(
            r_pdf.content.startswith(b"%PDF") or b"Balance Sheet" in r_pdf.content,
            f"Unexpected PDF prefix: {r_pdf.content[:60]!r}",
        )

    def test_06_ledger_filter_includes_only_ledger_journals(self):
        """C3: selecting a ledger keeps only the journals assigned to that ledger."""
        env = self._multi_env()
        pnl = env.ref("complete_consolidation.report_profit_and_loss")
        rng = {"filter": "custom", "date_from": "2026-01-01", "date_to": "2026-12-31"}
        elim_aml_ids = set(
            env["account.move.line"]
            .search([("journal_id", "=", self.elim_journal.id)])
            .ids
        )
        self.assertTrue(elim_aml_ids)

        elim_payload = pnl.get_report_information(
            {"date": rng, "selected_ledger_ids": [self.ldg_elim.id]}
        )
        elim_opts = elim_payload["options"]
        self.assertEqual(elim_opts["selected_ledger_ids"], [self.ldg_elim.id])
        self.assertEqual(elim_opts["ledgers_label"], "Test Eliminations")
        self.assertIn(
            {"id": self.ldg_elim.id, "name": "Test Eliminations"},
            elim_opts["available_ledgers"],
        )
        elim_by_id = {ln["id"]: ln for ln in elim_payload["lines"]}
        # Only the elimination move (income debit 20,000 / expense credit 20,000) remains.
        self.assertAlmostEqual(elim_by_id["pl_rev"]["raw_values"][0], -20000.0, places=2)
        self.assertAlmostEqual(elim_by_id["pl_opex"]["raw_values"][0], -20000.0, places=2)
        self.assertTrue(elim_by_id["pl_rev"]["aml_ids"])
        self.assertTrue(set(elim_by_id["pl_rev"]["aml_ids"]) <= elim_aml_ids)

        # The Operating ledger keeps the operating journals and excludes eliminations.
        op_payload = pnl.get_report_information(
            {"date": rng, "selected_ledger_ids": [self.ldg_operating.id]}
        )
        self.assertEqual(op_payload["options"]["ledgers_label"], "Test Operating")
        op_by_id = {ln["id"]: ln for ln in op_payload["lines"]}
        self.assertTrue(op_by_id["pl_rev"]["aml_ids"])
        self.assertFalse(set(op_by_id["pl_rev"]["aml_ids"]) & elim_aml_ids)

        # Unfiltered report includes the elimination journal.
        all_payload = pnl.get_report_information({"date": rng})
        all_by_id = {ln["id"]: ln for ln in all_payload["lines"]}
        self.assertTrue(set(all_by_id["pl_rev"]["aml_ids"]) & elim_aml_ids)

        # Horizontal group by ledger still yields one column per ledger (C1 consumer).
        hg_ldg = env.ref("complete_consolidation.horizontal_group_ledger")
        hg_payload = pnl.get_report_information(
            {"date": rng, "selected_horizontal_group_id": hg_ldg.id}
        )
        labels = [h["label"] for h in hg_payload["column_headers"]]
        self.assertIn("Test Operating", labels)
        self.assertIn("Test Eliminations", labels)
        self.assertIn("Total", labels)

    def test_07_consolidation_menus_are_reachable(self):
        """C2: dedicated Consolidation submenu exposes the four reports without duplicates."""
        parent = self.env.ref("complete_consolidation.menu_consolidation")
        self.assertEqual(parent.name, "Consolidation")
        self.assertEqual(parent.parent_id, self.env.ref("account.menu_finance_reports"))
        self.assertTrue(parent.active)
        self.assertNotEqual(
            parent.parent_id,
            self.env.ref("account.account_reports_legal_statements_menu"),
        )
        # The legacy inactive Audit Reports folder is gone.
        self.assertFalse(
            self.env.ref(
                "complete_consolidation.account_reports_audit_reports_menu",
                raise_if_not_found=False,
            )
        )
        expected = {
            "complete_consolidation.menu_consolidation_balance_sheet": (
                "complete_consolidation.action_consolidation_balance_sheet",
                "consolidation-balance-sheet",
            ),
            "complete_consolidation.menu_consolidation_profit_and_loss": (
                "complete_consolidation.action_consolidation_profit_and_loss",
                "consolidation-profit-and-loss",
            ),
            "complete_consolidation.menu_consolidation_trial_balance": (
                "complete_consolidation.action_consolidation_trial_balance",
                "consolidation-trial-balance",
            ),
            "complete_consolidation.menu_consolidation_general_ledger": (
                "complete_consolidation.action_consolidation_general_ledger",
                "consolidation-general-ledger",
            ),
        }
        admin = self.env.ref("base.user_admin")
        visible = self.env["ir.ui.menu"].with_user(admin)._visible_menu_ids()
        self.assertIn(parent.id, visible)
        for menu_xmlid, (action_xmlid, path) in expected.items():
            menu = self.env.ref(menu_xmlid)
            action = self.env.ref(action_xmlid)
            self.assertTrue(menu.active, menu_xmlid)
            self.assertEqual(menu.parent_id, parent, menu_xmlid)
            self.assertEqual(menu.action, action, menu_xmlid)
            self.assertIn(menu.id, visible, menu_xmlid)
            self.assertEqual(action.tag, "consolidation_account_report", action_xmlid)
            self.assertEqual(action.path, path, action_xmlid)
        # Standard report names are not duplicated under the legal statements menu.
        legal_children = self.env.ref(
            "account.account_reports_legal_statements_menu"
        ).child_id
        self.assertFalse(
            legal_children & self.env["ir.ui.menu"].search(
                [("id", "in", [self.env.ref(x).id for x in expected])]
            )
        )
        # Horizontal group configuration is reachable from the same submenu.
        hg_menu = self.env.ref("complete_consolidation.menu_horizontal_groups")
        self.assertTrue(hg_menu.active)
        self.assertEqual(hg_menu.parent_id, parent)
        self.assertEqual(
            hg_menu.action,
            self.env.ref("account_reports.action_account_report_horizontal_groups"),
        )
        self.assertIn(hg_menu.id, visible)
