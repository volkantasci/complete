# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase  # doc-pay


class PayrollDocumentsInstallCase(TransactionCase):  # doc-pay
    def test_documents_hr_payroll_installs_by_itself(self):  # doc-pay
        module = self.env["ir.module.module"].search(  # doc-pay
            [("name", "=", "documents_hr_payroll")]  # doc-pay
        )
        self.assertEqual(module.state, "installed")  # doc-pay
        self.assertTrue(module.auto_install)  # doc-pay
        self.assertFalse(module.application)  # doc-pay
        self.assertEqual(
            set(module.dependencies_id.mapped("name")),  # doc-pay
            {"documents_hr", "hr_payroll"},  # doc-pay
        )
        self.assertTrue(
            self.env["hr.employee"]._fields.get(  # doc-pay
                "hr_employee_payroll_folder_id"  # doc-pay
            )
        )
        self.assertTrue(
            self.env["hr.payslip"]._fields.get("document_access_url")  # doc-pay
        )
        self.assertIn("hr.payslip.send.mail", self.env)  # doc-pay
        self.assertIn(
            "payroll.overwrite.employee.declaration", self.env  # doc-pay
        )
        self.assertTrue(
            self.env["res.company"]._fields.get(  # doc-pay
                "documents_hr_payroll_group_id"  # doc-pay
            )
        )
