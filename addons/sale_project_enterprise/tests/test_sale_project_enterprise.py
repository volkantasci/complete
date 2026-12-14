# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import os

from odoo.modules.module import get_module_path
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleProjectEnterprise(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Line = cls.env["account.analytic.line"]
        cls.project = cls.env["project.project"].create(
            {"name": "SPE Margin Grid Project"}
        )

    def _load_manifest(self):
        manifest_file = os.path.join(
            get_module_path("sale_project_enterprise"), "__manifest__.py"
        )
        with open(manifest_file, encoding="utf-8") as handle:
            return ast.literal_eval(handle.read())

    def test_01_manifest_metadata(self):
        manifest = self._load_manifest()
        self.assertEqual(manifest["name"], "Sale Project Enterprise")
        self.assertEqual(manifest["version"], "20.0.1.0.0")
        self.assertEqual(manifest["category"], "Sales/Sales")
        self.assertEqual(manifest["license"], "AGPL-3")
        self.assertEqual(
            manifest["depends"],
            ["sale_project", "project_enterprise", "analytic_enterprise"],
        )
        self.assertEqual(manifest["auto_install"], ["sale_project"])
        self.assertFalse(manifest["application"])

    def test_02_margins_action_binds_margin_grid(self):
        action = self.env.ref(
            "sale_project.action_analytic_reporting_inherit_sale_project"
        )
        self.assertIn("grid", action.view_mode.split(","))
        links = self.env["ir.actions.act_window.view"].search(
            [("act_window_id", "=", action.id), ("view_mode", "=", "grid")]
        )
        self.assertTrue(links)
        inherit_view = self.env.ref(
            "sale_project_enterprise.account_analytic_line_view_grid_inherit"
        )
        self.assertIn(inherit_view.id, links.mapped("view_id").ids)

    def test_03_action_real_margin_binds_margin_grid(self):
        res = self.project.action_real_margin()
        self.assertEqual(
            res["domain"], [("account_id", "in", self.project.account_id.ids)]
        )
        self.assertIn("display_name", res)
        grid_views = [
            view_id for view_id, view_type in res["views"] if view_type == "grid"
        ]
        margin_grid = self.env.ref(
            "sale_project_enterprise.account_analytic_line_report_view_grid"
        )
        self.assertEqual(grid_views, [margin_grid.id])

    def test_04_margin_grid_views_compile(self):
        inherit_view = self.env.ref(
            "sale_project_enterprise.account_analytic_line_view_grid_inherit"
        )
        report_view = self.env.ref(
            "sale_project_enterprise.account_analytic_line_report_view_grid"
        )
        for view in (inherit_view, report_view):
            self.assertEqual(view.type, "grid")
            self.assertEqual(view.model, "account.analytic.line")
            loaded = self.Line.get_view(view_id=view.id, view_type="grid")
            arch = loaded["arch"]
            self.assertIn('js_class="margin_analytic_line_grid"', arch)
            self.assertIn('class="o_grid_margin_grid"', arch)
            self.assertIn('name="billable_type"', arch)
            self.assertIn('name="amount"', arch)
        # The Margins-action grid keeps the analytic account section and
        # adds the billable type breakdown row (screens S19 / A25).
        loaded = self.Line.get_view(view_id=inherit_view.id, view_type="grid")
        self.assertIn('name="account_id"', loaded["arch"])
        self.assertIn('section="1"', loaded["arch"])
        # The single-project margin grid replaces the account row with the
        # category report and billable type rows.
        loaded = self.Line.get_view(view_id=report_view.id, view_type="grid")
        self.assertNotIn('name="account_id"', loaded["arch"])
        self.assertIn('name="category_report"', loaded["arch"])