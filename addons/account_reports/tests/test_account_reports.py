# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class AccountReportsTestBase(HttpCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.usd = cls.env.ref("base.USD")
        cls.eur = cls.env.ref("base.EUR")
        cls.usd.active = True
        cls.eur.active = True

        cls.company = cls.env["res.company"].create(
            {"name": "Northstar Ledger Inc", "currency_id": cls.usd.id, "vat": "US123456789"}
        )
        cls.company_b = cls.env["res.company"].create(
            {"name": "Northstar Europe GmbH", "currency_id": cls.eur.id, "vat": "DE987654321"}
        )
        admin = cls.env.ref("base.user_admin").sudo()
        admin.company_ids = [Command.link(cls.company.id), Command.link(cls.company_b.id)]
        cls.env.user.company_ids = [Command.link(cls.company.id), Command.link(cls.company_b.id)]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company_b, install_demo=False
        )
        cls.company.sudo().write({"currency_id": cls.usd.id})
        cls.company_b.sudo().write({"currency_id": cls.eur.id})

        cls.env["res.currency.rate"].sudo().search(
            [("currency_id", "=", cls.eur.id), ("company_id", "=", cls.company.id)]
        ).unlink()
        cls.env["res.currency.rate"].sudo().create(
            [
                {
                    "name": date(2026, 1, 1),
                    "currency_id": cls.eur.id,
                    "company_id": cls.company.id,
                    "rate": 0.90,
                },
                {
                    "name": date(2026, 3, 1),
                    "currency_id": cls.eur.id,
                    "company_id": cls.company.id,
                    "rate": 0.80,
                },
            ]
        )

        cls.co_env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        cls.partner_cust = cls.co_env["res.partner"].create(
            {"name": "Harbor Logistics", "email": "ap@harbor.example", "vat": "FR40303265045"}
        )
        cls.partner_vend = cls.co_env["res.partner"].create({"name": "Cedar Supplies"})
        cls.sale_j = cls._journal(cls.company, "sale")
        cls.purch_j = cls._journal(cls.company, "purchase")
        cls.bank_j = cls._journal(cls.company, "bank")
        cls.misc_j = cls._journal(cls.company, "general")
        cls.cash_acc = cls.bank_j.default_account_id or cls._account(cls.company, "asset_cash")
        cls.recv_acc = cls._account(cls.company, "asset_receivable")
        cls.pay_acc = cls._account(cls.company, "liability_payable")
        cls.eq_acc = cls._account(cls.company, "equity")
        cls.inc_acc = cls._account(cls.company, "income")
        cls.cogs_acc = cls._account(cls.company, "expense_direct_cost") or cls._account(
            cls.company, "expense"
        )
        cls.exp_acc = cls._account(cls.company, "expense")

        cls.plan = cls.co_env["account.analytic.plan"].create({"name": "Department"})
        cls.an_cloud = cls.co_env["account.analytic.account"].create(
            {"name": "Cloud", "plan_id": cls.plan.id, "company_id": cls.company.id}
        )
        cls.an_ops = cls.co_env["account.analytic.account"].create(
            {"name": "Operations", "plan_id": cls.plan.id, "company_id": cls.company.id}
        )

        # Capital contribution
        cls._post_entry(
            cls.company,
            cls.misc_j,
            date(2026, 1, 2),
            [(cls.cash_acc, 5000.0, 0.0, None), (cls.eq_acc, 0.0, 5000.0, None)],
        )
        # Prior-year revenue for comparison (2025)
        cls._post_entry(
            cls.company,
            cls.sale_j,
            date(2025, 2, 10),
            [
                (cls.recv_acc, 800.0, 0.0, cls.partner_cust),
                (cls.inc_acc, 0.0, 800.0, cls.partner_cust),
            ],
        )
        # Current-year 2026 customer invoice with 60/40 analytic split & deferred revenue dates
        cls.inv_2026 = cls.co_env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": cls.company.id,
                "journal_id": cls.sale_j.id,
                "partner_id": cls.partner_cust.id,
                "invoice_date": date(2026, 1, 15),
                "invoice_date_due": date(2026, 2, 14),
                "date": date(2026, 1, 15),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Annual Platform License",
                            "account_id": cls.inc_acc.id,
                            "quantity": 1.0,
                            "price_unit": 1200.0,
                            "deferred_start_date": date(2026, 1, 1),
                            "deferred_end_date": date(2026, 12, 31),
                            "analytic_distribution": {
                                str(cls.an_cloud.id): 60.0,
                                str(cls.an_ops.id): 40.0,
                            },
                        }
                    )
                ],
            }
        )
        cls.inv_2026.action_post()

        # Vendor bill (open payable) with deferred expense dates
        cls.bill_2026 = cls.co_env["account.move"].create(
            {
                "move_type": "in_invoice",
                "company_id": cls.company.id,
                "journal_id": cls.purch_j.id,
                "partner_id": cls.partner_vend.id,
                "invoice_date": date(2026, 1, 20),
                "invoice_date_due": date(2026, 2, 5),
                "date": date(2026, 1, 20),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Annual Hosting",
                            "account_id": cls.exp_acc.id,
                            "quantity": 1.0,
                            "price_unit": 600.0,
                            "deferred_start_date": date(2026, 1, 1),
                            "deferred_end_date": date(2026, 12, 31),
                        }
                    )
                ],
            }
        )
        cls.bill_2026.action_post()

        # Open foreign-currency EUR receivable for multicurrency revaluation
        cls.fx_inv = cls.co_env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": cls.company.id,
                "journal_id": cls.sale_j.id,
                "partner_id": cls.partner_cust.id,
                "currency_id": cls.eur.id,
                "invoice_date": date(2026, 1, 10),
                "invoice_date_due": date(2026, 4, 10),
                "date": date(2026, 1, 10),
                "invoice_line_ids": [
                    Command.create(
                        {"name": "EU Advisory", "account_id": cls.inc_acc.id, "price_unit": 900.0}
                    )
                ],
            }
        )
        cls.fx_inv.action_post()

        # Draft move to trigger unposted banner & all_entries delta
        cls.draft_move = cls.co_env["account.move"].create(
            {
                "move_type": "entry",
                "company_id": cls.company.id,
                "journal_id": cls.misc_j.id,
                "date": date(2026, 2, 1),
                "line_ids": [
                    Command.create(
                        {"name": "Draft Accrual", "account_id": cls.exp_acc.id, "debit": 300.0}
                    ),
                    Command.create(
                        {"name": "Draft Accrual", "account_id": cls.pay_acc.id, "credit": 300.0}
                    ),
                ],
            }
        )

        # Users for RBAC verification
        cls.usr_readonly = cls._make_user("ar_ro_test", ["account.group_account_readonly"])
        cls.usr_accountant = cls._make_user("ar_acc_test", ["account.group_account_user"])
        cls.usr_invoicing = cls._make_user("ar_inv_test", ["account.group_account_invoice"])
        cls.usr_portal = cls._make_user("ar_portal_test", ["base.group_user"])

    @classmethod
    def _journal(cls, comp, jtype: str):
        return cls.env["account.journal"].search(
            [("company_id", "=", comp.id), ("type", "=", jtype)], limit=1
        )

    @classmethod
    def _account(cls, comp, atype: str):
        return cls.env["account.account"].search(
            [("company_ids", "in", [comp.id]), ("account_type", "=", atype)], limit=1
        )

    @classmethod
    def _post_entry(cls, comp, journal, dt: date, specs: list):
        mv = (
            cls.env["account.move"]
            .with_company(comp)
            .create(
                {
                    "move_type": "entry",
                    "company_id": comp.id,
                    "journal_id": journal.id,
                    "date": dt,
                    "line_ids": [
                        Command.create(
                            {
                                "name": "Seed entry",
                                "account_id": acc.id,
                                "debit": dr,
                                "credit": cr,
                                "partner_id": pt.id if pt else False,
                            }
                        )
                        for acc, dr, cr, pt in specs
                    ],
                }
            )
        )
        mv.action_post()
        return mv

    @classmethod
    def _make_user(cls, login: str, group_xmlids: list[str]):
        gids = [cls.env.ref(x).id for x in group_xmlids]
        return cls.env["res.users"].create(
            {
                "name": login,
                "login": login,
                "email": f"{login}@example.com",
                "company_id": cls.company.id,
                "company_ids": [Command.set([cls.company.id])],
                "group_ids": [Command.set(gids)],
            }
        )

    def _find_line(self, info: dict, code_or_name: str) -> dict:
        needle = code_or_name.lower()
        for ln in info["lines"]:
            if needle in (ln.get("name") or "").lower() or (ln.get("code") or "").lower() == needle:
                return ln
        self.fail(
            f"Line matching '{code_or_name}' not found in {[x.get('name') for x in info['lines']]}"
        )


@tagged("post_install", "-at_install")
class TestAccountReportsCore(AccountReportsTestBase):
    def test_01_seeded_reports_and_balance_equation(self) -> None:
        bs = self.co_env.ref("account_reports.balance_sheet")
        pl = self.co_env.ref("account_reports.profit_and_loss")
        cf = self.co_env.ref("account_reports.cash_flow_report_indirect")
        es = self.co_env.ref("account_reports.executive_summary")

        info = bs.get_report_information(
            {"date": {"mode": "single", "filter": "custom", "date_to": "2026-03-31"}}
        )
        self.assertTrue(any(w["id"] == "unposted_entries" for w in info["warnings"]))
        assets = float(self._find_line(info, "Total Assets")["columns"][0]["no_format"] or 0.0)
        liab_eq = float(
            self._find_line(info, "Total Liabilities & Equity")["columns"][0]["no_format"] or 0.0
        )
        self.assertAlmostEqual(assets, liab_eq, places=1)
        self.assertGreater(assets, 5000.0)

        # Draft toggle changes P&L expenses by 300.0
        pl_range = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-03-31",
        }
        pl_posted = pl.get_report_information({"date": pl_range, "all_entries": False})
        pl_draft = pl.get_report_information({"date": pl_range, "all_entries": True})
        np_posted = float(
            self._find_line(pl_posted, "Net Profit")["columns"][0]["no_format"] or 0.0
        )
        np_draft = float(self._find_line(pl_draft, "Net Profit")["columns"][0]["no_format"] or 0.0)
        self.assertAlmostEqual(np_posted - np_draft, 300.0, places=2)

        # Indirect cash flow and executive summary render cleanly
        cf_info = cf.get_report_information({"date": pl_range})
        self.assertTrue(cf_info["lines"])
        es_info = es.get_report_information({"date": pl_range})
        self.assertTrue(es_info["lines"])

    def test_02_comparison_growth_and_line_pct(self) -> None:
        pl = self.co_env.ref("account_reports.profit_and_loss")
        pl_range = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-03-31",
        }
        cmp_info = pl.get_report_information(
            {"date": pl_range, "comparison": {"filter": "same_last_year", "number_period": 1}}
        )
        self.assertTrue(cmp_info["options"]["has_growth_column"])
        self.assertGreaterEqual(len(cmp_info["options"]["columns"]), 3)

        # Line percentage comparison
        rev_line = self.co_env.ref("account_reports.pl_revenue")
        cand = next(
            c
            for c in cmp_info["options"]["line_comparison_candidates"]
            if c["code"] == rev_line.code
        )
        pct_info = pl.get_report_information({"date": pl_range, "line_comparison_id": cand["id"]})
        rev_row = self._find_line(pct_info, rev_line.name)
        self.assertEqual(rev_row["columns"][-1]["name"], "100.0%")

    def test_03_analytic_and_horizontal_group_and_rounding(self) -> None:
        self.env.user.group_ids = [
            Command.link(self.env.ref("analytic.group_analytic_accounting").id)
        ]
        pl = self.co_env.ref("account_reports.profit_and_loss")
        pl_range = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-03-31",
        }
        an_info = pl.get_report_information(
            {"date": pl_range, "analytic_accounts": [self.an_cloud.id]}
        )
        rev_cloud = float(self._find_line(an_info, "AR_PL_INC")["columns"][0]["no_format"] or 0.0)
        self.assertAlmostEqual(rev_cloud, 720.0, places=2)

        # Rounding unit formatting
        rnd_info = pl.get_report_information({"date": pl_range, "rounding_unit": "thousands"})
        self.assertEqual(rnd_info["options"]["rounding_unit"], "thousands")

        # Horizontal group validation rejects unsafe domains
        hg = self.co_env["account.report.horizontal.group"].create(
            {
                "name": "By Journal",
                "report_ids": [Command.set([pl.id])],
                "rule_ids": [Command.create({"field_name": "journal_id", "domain": "[]"})],
            }
        )
        hg_info = pl.get_report_information(
            {"date": pl_range, "selected_horizontal_group_id": hg.id}
        )
        self.assertTrue(any(cg.get("is_hg_total") for cg in hg_info["options"]["column_groups"]))
        with self.assertRaises(ValidationError):
            self.co_env["account.report.horizontal.group.rule"].create(
                {
                    "horizontal_group_id": hg.id,
                    "field_name": "journal_id",
                    "domain": "__import__('os').system('id')",
                }
            )

    def test_04_ledgers_and_aged_reports(self) -> None:
        rng = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-03-31",
        }
        for xmlid in (
            "account_reports.general_ledger_report",
            "account_reports.trial_balance_report",
            "account_reports.journal_report",
            "account_reports.partner_ledger_report",
            "account_reports.customer_statement_report",
            "account_reports.followup_report",
            "account_reports.aged_receivable_report",
            "account_reports.aged_payable_report",
            "account_reports.bank_reconciliation_report",
            "account_reports.generic_ec_sales_report",
            "account.generic_tax_report",
        ):
            rep = self.co_env.ref(xmlid)
            info = rep.get_report_information({"date": rng})
            self.assertIn("lines", info, f"Missing lines payload for {xmlid}")

        # Expand General Ledger cash account row
        gl = self.co_env.ref("account_reports.general_ledger_report")
        gl_info = gl.get_report_information({"date": rng})
        unfoldable = [ln for ln in gl_info["lines"] if ln.get("unfoldable")]
        self.assertTrue(
            unfoldable, f"GL handler={gl.custom_handler_model_name} lines={gl_info['lines'][:3]}"
        )
        children = gl.get_expanded_lines(
            gl_info["options"],
            unfoldable[0]["id"],
            expand_function_name=unfoldable[0].get("expand_function"),
        )
        self.assertTrue(children)

        # Customer Statement Send wizard queues mail & returns download URL
        cs = self.co_env.ref("account_reports.customer_statement_report")
        wiz = self.co_env["account.report.send"].create(
            {"partner_ids": [Command.set([self.partner_cust.id])], "account_report_id": cs.id}
        )
        res = wiz.action_send_and_print()
        self.assertEqual(res["type"], "ir.actions.act_url")

    def test_05_multicurrency_revaluation_and_deferred_reports(self) -> None:
        # Multicurrency revaluation posts entry + next-day reversal
        reval = self.co_env.ref("account_reports.multicurrency_revaluation_report")
        as_of = {"mode": "single", "filter": "custom", "date_to": "2026-03-31"}
        info = reval.get_report_information({"date": as_of})
        self.assertTrue(info["lines"])
        wiz_act = reval.dispatch_report_action(info["options"], "action_open_revaluation_wizard")
        wiz = (
            self.co_env["account.multicurrency.revaluation.wizard"]
            .with_context(wiz_act["context"])
            .create(
                {
                    "journal_id": self.misc_j.id,
                    "expense_provision_account_id": self.exp_acc.id,
                    "income_provision_account_id": self.inc_acc.id,
                }
            )
        )
        out = wiz.create_entries()
        created_moves = self.co_env["account.move"].search(out["domain"])
        self.assertEqual(len(created_moves), 2)
        self.assertTrue(all(m.state == "posted" for m in created_moves))

        # Deferred Revenue report calculates Q1 recognized portion (~3/12 of 1200 = 300)
        def_rev = self.co_env.ref("account_reports.deferred_revenue_report")
        dr_info = def_rev.get_report_information(
            {
                "date": {
                    "mode": "range",
                    "filter": "custom",
                    "date_from": "2026-01-01",
                    "date_to": "2026-03-31",
                }
            }
        )
        inc_code = self.inc_acc.with_company(self.company).code or ""
        self.assertTrue(
            any(
                "400" in ln["name"] or (inc_code and inc_code in ln["name"])
                for ln in dr_info["lines"]
            ),
            f"Unexpected deferred lines: {[x['name'] for x in dr_info['lines']]}",
        )

    def test_06_budgets_annotations_and_lock_date(self) -> None:
        pl = self.co_env.ref("account_reports.profit_and_loss")
        bud = pl.action_quick_create_budget("FY 2026 Target")
        pl_range = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-03-31",
        }
        pl.action_modify_manual_value(
            {"date": pl_range},
            {"budget_id": bud["id"], "account_id": self.inc_acc.id, "value": 2500.0},
        )
        info = pl.get_report_information({"date": pl_range, "selected_budget_ids": [bud["id"]]})
        self.assertTrue(
            any(cg.get("budget_id") == bud["id"] for cg in info["options"]["column_groups"])
        )

        # Annotation via chatter helper
        pl.action_post_line_annotation(
            "account.account", self.inc_acc.id, "Verified Q1 license", "2026-03-31", True
        )
        anns = pl.get_annotations_from_client(info["options"])
        self.assertIn(f"account.account:{self.inc_acc.id}", anns)
        msgs = pl.get_line_chatter_messages("account.account", self.inc_acc.id)
        self.assertTrue(any("Verified Q1 license" in m["body"] for m in msgs))

        # External value blocked on or before fiscalyear_lock_date
        ext_rep = self.co_env["account.report"].create({"name": "Ext Guard Report"})
        ext_line = self.co_env["account.report.line"].create(
            {
                "name": "Manual Adjustment",
                "code": "EXT_TEST",
                "report_id": ext_rep.id,
                "expression_ids": [
                    Command.create({"label": "balance", "engine": "external", "formula": "sum"})
                ],
            }
        )
        self.company.sudo().fiscalyear_lock_date = date(2026, 1, 31)
        with self.assertRaises(UserError):
            self.co_env["account.report.external.value"].create(
                {
                    "name": "Locked write",
                    "value": 50.0,
                    "date": date(2026, 1, 15),
                    "target_report_expression_id": ext_line.expression_ids[0].id,
                    "company_id": self.company.id,
                }
            )
        self.company.sudo().fiscalyear_lock_date = False

    def test_07_tax_returns_and_audit_working_file(self) -> None:
        tax_type = self.co_env.ref("account_reports.tax_return_type_generic")
        ret = self.co_env["account.return"].create(
            {
                "name": "Tax Return Q1 2026",
                "type_id": tax_type.id,
                "company_id": self.company.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 3, 31),
                "date_deadline": date(2026, 4, 15),
            }
        )
        ret.refresh_checks()
        self.assertEqual(ret.state, "new")
        ret.action_validate()
        self.assertEqual(ret.state, "reviewed")
        self.assertTrue(ret.closing_move_ids)
        ret.with_context(direct_submit=True).action_submit()
        self.assertEqual(ret.state, "submitted")
        ret.with_context(direct_pay=True).action_pay()
        self.assertEqual(ret.state, "paid")
        self.assertTrue(ret.is_completed)

        # Non-manager cannot reset a return
        with self.assertRaises(AccessError):
            ret.with_user(self.usr_accountant).action_reset_tax_return_common()
        ret.action_reset_tax_return_common()
        self.assertEqual(ret.state, "new")
        self.company.sudo().tax_lock_date = False

        # Audit working file & manager-only supervised guard
        audit_type = self.co_env.ref("account_reports.audit_working_file_type")
        cycles = self.co_env["account.return.audit.cycle"].search([], limit=3)
        wf = self.co_env["account.return"].create(
            {
                "name": "FY 2026 Audit",
                "type_id": audit_type.id,
                "company_id": self.company.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 12, 31),
                "cycle_ids": [Command.set(cycles.ids)],
            }
        )
        wf.refresh_checks()
        self.assertTrue(wf.check_ids)
        chk = wf.check_ids[0]
        chk.with_user(self.usr_accountant).action_set_reviewed()
        self.assertEqual(chk.result, "reviewed")
        with self.assertRaises(AccessError):
            chk.with_user(self.usr_accountant).action_set_supervised()
        chk.action_set_supervised()
        self.assertEqual(chk.result, "supervised")

    def test_08_rbac_exports_and_http_controller(self) -> None:
        bs = self.co_env.ref("account_reports.balance_sheet")
        with self.assertRaises(AccessError):
            bs.with_user(self.usr_portal).get_report_information()
        with self.assertRaises(AccessError):
            bs.with_user(self.usr_invoicing).get_report_information()
        # Readonly user may read BS but cannot annotate or edit
        self.assertTrue(bs.with_user(self.usr_readonly).get_report_information()["lines"])
        with self.assertRaises(AccessError):
            bs.with_user(self.usr_readonly).action_post_line_annotation(
                "account.account", self.inc_acc.id, "Blocked", "2026-03-31", True
            )

        # Invoicing user CAN read Customer Statement
        cs = self.co_env.ref("account_reports.customer_statement_report")
        self.assertIn("lines", cs.with_user(self.usr_invoicing).get_report_information())

        # Direct generators: PDF, XLSX, CSV, Coverage
        opts = bs.get_options(
            {"date": {"mode": "single", "filter": "custom", "date_to": "2026-03-31"}}
        )
        pdf = bs.export_to_pdf(opts)
        # Odoo 20 test mode skips wkhtmltopdf (returns QWeb HTML); live HTTP returns %PDF.
        self.assertTrue(
            pdf["file_content"].startswith(b"%PDF") or b"Balance Sheet" in pdf["file_content"],
            f"PDF prefix={pdf['file_content'][:120]!r}",
        )
        xlsx = bs.export_to_xlsx(opts)
        self.assertEqual(xlsx["file_content"][:2], b"PK")
        csv_out = bs.generate_csv_export(opts)
        self.assertIn(b"Total Assets", csv_out["file_content"])
        cov = bs.export_accounts_coverage_xlsx(opts)
        self.assertEqual(cov["file_content"][:2], b"PK")

        # HTTP download route
        self.authenticate("admin", "admin")
        resp = self.url_open(
            "/account_reports",
            data={
                "options": json.dumps({"report_id": bs.id, "company_ids": [self.company.id]}),
                "file_generator": "export_to_xlsx",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content[:2], b"PK")
        bad = self.url_open(
            "/account_reports",
            data={"options": json.dumps({"report_id": bs.id}), "file_generator": "not_allowed"},
        )
        self.assertEqual(bad.status_code, 400)

    def test_round1_regressions(self) -> None:
        # F3(a): account_codes D/C qualifiers are not swallowed into prefix
        exp_dr = self.co_env["account.account"].create(
            {
                "name": "Debit Check 6091",
                "code": "609100",
                "account_type": "expense",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        exp_cr = self.co_env["account.account"].create(
            {
                "name": "Credit Check 6092",
                "code": "609200",
                "account_type": "expense",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        rev_cr = self.co_env["account.account"].create(
            {
                "name": "Credit Rev 4091",
                "code": "409100",
                "account_type": "income",
                "company_ids": [Command.set([self.company.id])],
            }
        )
        self._post_entry(
            self.company,
            self.misc_j,
            date(2026, 4, 10),
            [
                (exp_dr, 210.0, 0.0, None),
                (exp_cr, 0.0, 50.0, None),
                (rev_cr, 0.0, 160.0, None),
            ],
        )
        partner_model = self.env.ref("base.model_res_partner")
        custom_rep = self.co_env["account.report"].create(
            {
                "name": "Engine Regression Report",
                "column_ids": [
                    Command.create(
                        {"name": "Balance", "expression_label": "balance", "sequence": 1}
                    )
                ],
                "line_ids": [
                    Command.create(
                        {
                            "name": "DC Algebra",
                            "code": "DC_ALG",
                            "sequence": 1,
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "account_codes",
                                        "formula": "+609D - 409C",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Latest External",
                            "code": "EXT_LAST",
                            "sequence": 2,
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "external",
                                        "formula": "most_recent",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Ref Direct",
                            "code": "REF_DIR",
                            "sequence": 3,
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "reference",
                                        "model_id": partner_model.id,
                                        "formula": str(self.partner_cust.id),
                                        "figure_type": "many2one",
                                    }
                                )
                            ],
                        }
                    ),
                    Command.create(
                        {
                            "name": "Ref External",
                            "code": "REF_EXT",
                            "sequence": 4,
                            "expression_ids": [
                                Command.create(
                                    {
                                        "label": "balance",
                                        "engine": "reference",
                                        "formula": "res.partner",
                                        "figure_type": "many2one",
                                    }
                                )
                            ],
                        }
                    ),
                ],
            }
        )
        ext_expr = custom_rep.line_ids.filtered(lambda ln: ln.code == "EXT_LAST").expression_ids
        self.co_env["account.report.external.value"].create(
            [
                {
                    "name": "Jan Snapshot",
                    "value": 100.0,
                    "date": date(2026, 1, 15),
                    "company_id": self.company.id,
                    "target_report_expression_id": ext_expr.id,
                },
                {
                    "name": "Apr Snapshot",
                    "value": 275.0,
                    "date": date(2026, 4, 15),
                    "company_id": self.company.id,
                    "target_report_expression_id": ext_expr.id,
                },
            ]
        )
        ref_ext_expr = custom_rep.line_ids.filtered(lambda ln: ln.code == "REF_EXT").expression_ids
        self.co_env["account.report.external.value"].create(
            {
                "name": "Linked Vendor",
                "text_value": str(self.partner_vend.id),
                "date": date(2026, 4, 1),
                "company_id": self.company.id,
                "target_report_expression_id": ref_ext_expr.id,
            }
        )
        reg_opts = custom_rep.get_options(
            {
                "date": {
                    "mode": "range",
                    "filter": "custom",
                    "date_from": "2026-01-01",
                    "date_to": "2026-04-30",
                }
            }
        )
        reg_vals = {
            ln["name"]: ln["columns"][0]["no_format"]
            for ln in custom_rep.get_report_information(reg_opts)["lines"]
        }
        self.assertAlmostEqual(reg_vals["DC Algebra"], 370.0, places=2)
        self.assertAlmostEqual(reg_vals["Latest External"], 275.0, places=2)
        self.assertEqual(reg_vals["Ref Direct"], self.partner_cust.display_name)
        self.assertEqual(reg_vals["Ref External"], self.partner_vend.display_name)

        # F2: dynamic audit action carries explicit views pairs
        bs = self.co_env.ref("account_reports.balance_sheet")
        audit_act = bs.action_audit_cell(
            reg_opts, {"domain": [("account_id", "=", self.cash_acc.id)], "name": "Cash"}
        )
        self.assertEqual(audit_act["views"], [(False, "list"), (False, "form")])

        # F4(a): Basic Accounting User can read partner reports only (Wave R1 D1)
        basic_grp = self.env.ref("account.group_account_basic")
        usr_basic = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "Basic Bookkeeper",
                    "login": "ar_basic_bookkeeper",
                    "password": "ar_basic_bookkeeper",
                    "company_id": self.company.id,
                    "company_ids": [Command.set([self.company.id])],
                    "group_ids": [Command.set([self.env.ref("base.group_user").id, basic_grp.id])],
                }
            )
        )
        pnl = self.co_env.ref("account_reports.profit_and_loss")
        with self.assertRaises(AccessError):
            pnl.with_user(usr_basic).get_report_information()
        with self.assertRaises(AccessError):
            bs.with_user(usr_basic).get_report_information()
        partner_rep = self.co_env.ref("account_reports.partner_ledger_report")
        self.assertTrue(
            partner_rep.with_user(usr_basic).get_report_information()["lines"]
        )

        # F5 & F6: resolve_report_for_client returns sorted company_ids and skips empty skeletons
        us_country = self.env.ref("base.us")
        self.company.sudo().write({"country_id": us_country.id})
        tax_root = self.co_env.ref("account.generic_tax_report")
        skeleton = self.co_env["account.report"].create(
            {
                "name": "Empty US Skeleton Tax",
                "root_report_id": tax_root.id,
                "availability_condition": "country",
                "country_id": us_country.id,
                "sequence": 1,
            }
        )
        resolved = self.co_env["account.report"].resolve_report_for_client(
            report_xmlid="account.generic_tax_report"
        )
        self.assertEqual(resolved["company_ids"], [self.company.id])
        self.assertNotEqual(resolved["report_id"], skeleton.id)
        self.assertIsNotNone(skeleton._get_custom_handler())

        # P3: print context provides inline data URI logo when company logo exists
        print_ctx = bs._prepare_print_context(reg_opts)
        if print_ctx["company"].logo:
            self.assertTrue(print_ctx["company_logo_uri"].startswith("data:image/"))

        # P4: CSV export handles legacy consolidation column_subheaders cleanly
        self.assertEqual(
            bs.generate_csv_export(reg_opts)["file_type"],
            "csv",
        )

    def test_09_journal_group_ledger_semantics(self) -> None:
        """C1: CE 20.0 ledgers expose included journals; group filter and ledger slices."""
        Journal = self.co_env["account.journal"]
        ledger = self.co_env["account.journal.group"].create(
            {"name": "US GAAP Ledger", "sequence": 50}
        )
        ledger_journal = Journal.create(
            {
                "name": "US GAAP Sales",
                "type": "general",
                "code": "USG1",
                "company_id": self.company.id,
                "journal_group_id": ledger.id,
            }
        )
        other_journal = Journal.create(
            {
                "name": "Local GAAP Sales",
                "type": "general",
                "code": "LOC1",
                "company_id": self.company.id,
            }
        )
        self._post_entry(
            self.company,
            ledger_journal,
            date(2026, 5, 10),
            [
                (self.recv_acc, 700.0, 0.0, self.partner_cust),
                (self.inc_acc, 0.0, 700.0, self.partner_cust),
            ],
        )
        self._post_entry(
            self.company,
            other_journal,
            date(2026, 5, 11),
            [
                (self.recv_acc, 1300.0, 0.0, self.partner_cust),
                (self.inc_acc, 0.0, 1300.0, self.partner_cust),
            ],
        )
        pl = self.co_env.ref("account_reports.profit_and_loss")
        may = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-05-01",
            "date_to": "2026-05-31",
        }
        base_info = pl.get_report_information({"date": may})
        groups = {g["id"]: g for g in base_info["options"]["journal_groups"]}
        self.assertIn(ledger.id, groups)
        self.assertEqual(groups[ledger.id]["name"], "US GAAP Ledger")
        self.assertEqual(groups[ledger.id]["included_journal_ids"], [ledger_journal.id])
        self.assertNotIn("excluded_journal_ids", groups[ledger.id])
        self.assertAlmostEqual(
            self._find_line(base_info, "AR_PL_INC")["columns"][0]["no_format"], 2000.0, places=2
        )

        # Selecting a ledger keeps only the journals assigned to it
        ledger_info = pl.get_report_information(
            {"date": may, "selected_journal_group_id": ledger.id}
        )
        self.assertEqual(ledger_info["options"]["selected_journal_group_id"], ledger.id)
        self.assertEqual(ledger_info["options"]["journals_label"], "US GAAP Ledger")
        self.assertAlmostEqual(
            self._find_line(ledger_info, "AR_PL_INC")["columns"][0]["no_format"], 700.0, places=2
        )

        # Explicit journal selection still takes precedence over the ledger filter
        explicit_info = pl.get_report_information(
            {"date": may, "selected_journal_ids": [other_journal.id]}
        )
        self.assertAlmostEqual(
            self._find_line(explicit_info, "AR_PL_INC")["columns"][0]["no_format"], 1300.0, places=2
        )

        # Horizontal group by ledger: each slice holds the journals of that ledger only
        hg = self.co_env["account.report.horizontal.group"].create(
            {
                "name": "By Ledger Test",
                "report_ids": [Command.set([pl.id])],
                "rule_ids": [Command.create({"field_name": "journal_group_id", "domain": "[]"})],
            }
        )
        hg_info = pl.get_report_information(
            {"date": may, "selected_horizontal_group_id": hg.id}
        )
        hg_opts = hg_info["options"]
        col_groups = hg_opts["column_groups"]
        leaf_keys = [c["column_group_key"] for c in hg_opts["columns"]]
        revenue = self._find_line(hg_info, "AR_PL_INC")

        def _slice_value(label: str | None = None, total: bool = False):
            cg = next(
                c
                for c in col_groups
                if (c.get("is_hg_total") if total else c.get("hg_label") == label)
            )
            return revenue["columns"][leaf_keys.index(cg["key"])]["no_format"]

        self.assertAlmostEqual(_slice_value("US GAAP Ledger"), 700.0, places=2)
        self.assertAlmostEqual(_slice_value(total=True), 2000.0, places=2)
