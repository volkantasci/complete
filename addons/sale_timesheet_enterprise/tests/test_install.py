# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleTimesheetEnterpriseInstall(TransactionCase):
    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "sale_timesheet_enterprise")], limit=1
        )
        self.assertTrue(module, "sale_timesheet_enterprise must be installed")
        self.assertEqual(module.state, "installed")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertFalse(module.application)

    def test_models_and_fields_are_available(self):
        for model_name in (
            "hr.timesheet.tip",
            "edit.billable.time.target",
        ):
            self.assertIn(model_name, self.env)
        for field_name in ("is_billable", "is_billable_select", "has_available_so"):
            self.assertIn(field_name, self.env["account.analytic.line"]._fields)
        for field_name in ("billable_time_target", "show_billable_time_target"):
            self.assertIn(field_name, self.env["hr.employee"]._fields)
            self.assertIn(field_name, self.env["hr.employee.public"]._fields)
        self.assertIn("timesheet_show_rates", self.env["res.company"]._fields)
        self.assertIn("timesheet_show_leaderboard", self.env["res.company"]._fields)
        self.assertIn("invoiced_timesheet", self.env["res.config.settings"]._fields)
        self.assertIn("billing_target", self.env["timesheets.analysis.report"]._fields)
        self.assertIn("billing_time_target", self.env["timesheets.analysis.report"]._fields)
