# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestAnalyticEnterprise(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Line = cls.env["account.analytic.line"]
        cls.company = cls.env.company

    def _set_fiscal_year(self, last_month, last_day):
        self.company.write(
            {"fiscalyear_last_month": last_month, "fiscalyear_last_day": last_day}
        )

    def test_01_grid_compute_year_range_calendar_year(self):
        self._set_fiscal_year("12", 31)
        res = self.Line.grid_compute_year_range("2026-06-15")
        self.assertEqual(res, {"date_from": "2026-01-01", "date_to": "2026-12-31"})
        # Boundaries of the fiscal year are returned as ISO strings.
        res_jan = self.Line.grid_compute_year_range("2026-01-01")
        res_dec = self.Line.grid_compute_year_range("2026-12-31")
        self.assertEqual(res_jan, res_dec)

    def test_02_grid_compute_year_range_non_calendar_year(self):
        # Fiscal year running from April 1st to March 31st.
        self._set_fiscal_year("3", 31)
        res = self.Line.grid_compute_year_range("2026-06-15")
        self.assertEqual(res, {"date_from": "2026-04-01", "date_to": "2027-03-31"})
        # A date inside the same fiscal year maps to the same window.
        res_early = self.Line.grid_compute_year_range("2026-02-15")
        self.assertEqual(res_early, {"date_from": "2025-04-01", "date_to": "2026-03-31"})

    def test_03_grid_compute_year_range_default_anchor(self):
        self._set_fiscal_year("12", 31)
        res = self.Line.grid_compute_year_range(False)
        self.assertIn("date_from", res)
        self.assertIn("date_to", res)
        self.assertLessEqual(res["date_from"], res["date_to"])

    def test_04_grid_view_compilation(self):
        view = self.env.ref(
            "analytic_enterprise.account_analytic_line_report_view_grid"
        )
        self.assertEqual(view.type, "grid")
        self.assertEqual(view.model, "account.analytic.line")
        self.assertIn('js_class="analytic_line_grid"', view.arch)
        self.assertIn('edit="false"', view.arch)
        self.assertIn('display_empty="1"', view.arch)
        self.assertIn('section="1"', view.arch)
        self.assertIn('span="year"', view.arch)
        loaded = self.env["account.analytic.line"].get_view(
            view_id=view.id, view_type="grid"
        )
        self.assertIn("Analytic Reporting", loaded["arch"])
        self.assertIn('name="amount"', loaded["arch"])

    def test_05_actions_expose_grid_view_mode(self):
        grid_view = self.env.ref(
            "analytic_enterprise.account_analytic_line_report_view_grid"
        )
        entries = self.env.ref("analytic.account_analytic_line_action_entries")
        entries_modes = entries.view_mode.split(",")
        self.assertIn("grid", entries_modes)
        # The list view stays the default (first) mode.
        self.assertEqual(entries_modes[0], "list")
        entries_grid_links = self.env["ir.actions.act_window.view"].search(
            [("act_window_id", "=", entries.id), ("view_mode", "=", "grid")]
        )
        self.assertTrue(entries_grid_links)
        self.assertIn(grid_view.id, entries_grid_links.mapped("view_id").ids)

        reporting = self.env.ref("account.action_analytic_reporting")
        reporting_modes = reporting.view_mode.split(",")
        self.assertIn("grid", reporting_modes)
        # The pivot view stays the default (first) mode.
        self.assertEqual(reporting_modes[0], "pivot")
        reporting_grid_links = self.env["ir.actions.act_window.view"].search(
            [("act_window_id", "=", reporting.id), ("view_mode", "=", "grid")]
        )
        self.assertTrue(reporting_grid_links)
        self.assertIn(grid_view.id, reporting_grid_links.mapped("view_id").ids)

    def test_06_web_grid_read_matrix_monthly_aggregation(self):
        plan = self.env["account.analytic.plan"].create({"name": "AE Test Plan"})
        account = self.env["account.analytic.account"].create(
            {"name": "AE Grid Account", "plan_id": plan.id, "company_id": self.company.id}
        )
        self.Line.create(
            [
                {
                    "name": "AE line 1",
                    "account_id": account.id,
                    "company_id": self.company.id,
                    "date": "2026-01-05",
                    "amount": 120.0,
                },
                {
                    "name": "AE line 2",
                    "account_id": account.id,
                    "company_id": self.company.id,
                    "date": "2026-01-20",
                    "amount": 30.0,
                },
                {
                    "name": "AE line 3",
                    "account_id": account.id,
                    "company_id": self.company.id,
                    "date": "2026-02-10",
                    "amount": 7.5,
                },
            ]
        )
        matrix = self.Line.web_grid_read_matrix(
            domain=[("account_id", "=", account.id)],
            row_fields=["account_id"],
            section_field=False,
            col_field="date",
            measure_field="amount",
            start_date="2026-01-01",
            end_date="2026-01-31",
            step="month",
        )
        self.assertEqual(len(matrix["entries"]), 1)
        entry = matrix["entries"][0]
        self.assertEqual(entry["col_key"], "2026-01")
        self.assertAlmostEqual(entry["value"], 150.0)
        self.assertEqual(entry["count"], 2)