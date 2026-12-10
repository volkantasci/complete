# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAccountReportsCashBasis(TransactionCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.company = cls.env["res.company"].create(
            {"name": "CashBasis Spec Co", "currency_id": cls.env.ref("base.USD").id}
        )
        cls.env.user.company_ids = [Command.link(cls.company.id)]
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=cls.company, install_demo=False
        )
        cls.co_env = cls.env(context={**cls.env.context, "allowed_company_ids": [cls.company.id]})
        cls.partner = cls.co_env["res.partner"].create({"name": "Maple Retail LLC"})
        cls.sale_j = cls.co_env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "sale")], limit=1
        )
        cls.bank_j = cls.co_env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "=", "bank")], limit=1
        )
        cls.income_acc = cls.co_env["account.account"].search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "income")], limit=1
        )
        cls.recv_acc = cls.co_env["account.account"].search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "asset_receivable")],
            limit=1,
        )
        cls.plan = cls.co_env["account.analytic.plan"].create({"name": "Division"})
        cls.analytic_acc = cls.co_env["account.analytic.account"].create(
            {"name": "East Region", "plan_id": cls.plan.id, "company_id": cls.company.id}
        )
        cls.invoice = cls.co_env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": cls.company.id,
                "journal_id": cls.sale_j.id,
                "partner_id": cls.partner.id,
                "invoice_date": date(2026, 1, 15),
                "date": date(2026, 1, 15),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Annual Subscription",
                            "account_id": cls.income_acc.id,
                            "quantity": 1.0,
                            "price_unit": 1000.0,
                            "analytic_distribution": {str(cls.analytic_acc.id): 100.0},
                        }
                    )
                ],
            }
        )
        cls.invoice.action_post()
        inv_recv_line = cls.invoice.line_ids.filtered(
            lambda ln: ln.account_id.account_type == "asset_receivable"
        )[:1]
        cls.recv_acc = inv_recv_line.account_id
        # Partial cash receipt of 400.00 in February 2026
        bank_acc = cls.bank_j.default_account_id or cls.co_env["account.account"].search(
            [("company_ids", "in", [cls.company.id]), ("account_type", "=", "asset_cash")], limit=1
        )
        cls.payment_move = cls.co_env["account.move"].create(
            {
                "move_type": "entry",
                "company_id": cls.company.id,
                "journal_id": cls.bank_j.id,
                "date": date(2026, 2, 10),
                "line_ids": [
                    Command.create(
                        {
                            "name": "Wire 40%",
                            "account_id": bank_acc.id,
                            "partner_id": cls.partner.id,
                            "debit": 400.0,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Wire 40%",
                            "account_id": cls.recv_acc.id,
                            "partner_id": cls.partner.id,
                            "credit": 400.0,
                        }
                    ),
                ],
            }
        )
        cls.payment_move.action_post()
        to_rec = (cls.invoice.line_ids + cls.payment_move.line_ids).filtered(
            lambda ln: ln.account_id == cls.recv_acc
        )
        assert len(to_rec) == 2, f"Expected 2 receivable lines, got {to_rec}"
        to_rec.reconcile()

    def _line_val(self, info: dict, name_sub: str) -> float:
        for ln in info["lines"]:
            if name_sub.lower() in (ln.get("name") or "").lower():
                cols = ln.get("columns") or []
                if cols:
                    return float(cols[0].get("no_format") or 0.0)
        return 0.0

    def test_a18_cash_basis_prorata_and_audit(self) -> None:
        pnl = self.co_env.ref("account_reports.profit_and_loss")
        self.assertTrue(pnl.filter_cash_basis)
        jan_range = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-01-01",
            "date_to": "2026-01-31",
        }
        feb_range = {
            "mode": "range",
            "filter": "custom",
            "date_from": "2026-02-01",
            "date_to": "2026-02-28",
        }

        jan_accrual = pnl.get_report_information({"date": jan_range, "cash_basis": False})
        jan_cash = pnl.get_report_information({"date": jan_range, "cash_basis": True})
        feb_cash = pnl.get_report_information({"date": feb_range, "cash_basis": True})

        self.assertAlmostEqual(self._line_val(jan_accrual, "Revenue"), 1000.0, places=2)
        self.assertAlmostEqual(self._line_val(jan_cash, "Revenue"), 0.0, places=2)
        self.assertAlmostEqual(self._line_val(feb_cash, "Revenue"), 400.0, places=2)
        self.assertIn("Cash Basis", feb_cash["options"]["extra_options_label"])

        # Analytic temp table is prorated identically to 40%
        self.co_env.cr.execute(
            "SELECT COALESCE(SUM(amount), 0) "
            "FROM pg_temp.analytic_cash_basis_temp_account_move_line "
            "WHERE date >= '2026-02-01'"
        )
        an_sum = float(self.co_env.cr.fetchone()[0] or 0.0)
        self.assertAlmostEqual(abs(an_sum), 400.0, places=2)

        # Unpaid invoice excluded from impacting_cash_basis domain
        unpaid = self.co_env["account.move"].create(
            {
                "move_type": "out_invoice",
                "company_id": self.company.id,
                "journal_id": self.sale_j.id,
                "partner_id": self.partner.id,
                "invoice_date": date(2026, 1, 20),
                "date": date(2026, 1, 20),
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Unpaid Fee",
                            "account_id": self.income_acc.id,
                            "price_unit": 250.0,
                        }
                    )
                ],
            }
        )
        unpaid.action_post()
        impacting = self.co_env["account.move"].search([("impacting_cash_basis", "=", True)])
        self.assertIn(self.invoice, impacting)
        self.assertIn(self.payment_move, impacting)
        self.assertNotIn(unpaid, impacting)
