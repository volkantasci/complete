# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase


class PayrollDocumentsInstallCase(TransactionCase):
    def test_documents_hr_payroll_installs_by_itself(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "documents_hr_payroll")]
        )
        self.assertEqual(module.state, "installed")
        self.assertTrue(module.auto_install)
        self.assertFalse(module.application)
        self.assertEqual(
            set(module.dependencies_id.mapped("name")),
            {"documents_hr", "hr_payroll"},
        )
        self.assertTrue(
            self.env["hr.employee"]._fields.get(
                "hr_employee_payroll_folder_id"
            )
        )
        self.assertTrue(
            self.env["hr.payslip"]._fields.get("document_access_url")
        )
        self.assertIn("hr.payslip.send.mail", self.env)
        self.assertIn(
            "payroll.overwrite.employee.declaration", self.env
        )
        self.assertTrue(
            self.env["res.company"]._fields.get(
                "documents_hr_payroll_group_id"
            )
        )
