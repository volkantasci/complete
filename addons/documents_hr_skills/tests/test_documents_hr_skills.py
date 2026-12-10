# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import base64

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHubDocumentsHrSkills(TransactionCase):
    def test_reserved_certificate_folder_and_resume_archive(self):
        emp = self.env["hr.employee"].create({"name": "Certified Engineer E2"})
        cert_folder = emp.hr_employee_certificate_folder_id
        self.assertTrue(cert_folder)
        self.assertEqual(cert_folder.name, "Certificate")
        self.assertEqual(cert_folder.folder_id, emp.hr_employee_folder_id)

        # Updating company subfolders must never remove empty reserved Certificate subfolder
        self.env.company.write({"employee_subfolders": "Onboarding, Reviews"})
        self.env.company.write({"employee_subfolders": ""})
        self.assertTrue(cert_folder.exists())

        line = self.env["hr.resume.line"].create(
            {
                "employee_id": emp.id,
                "name": "Safety Qualification 2026",
                "certificate_file": base64.b64encode(b"%PDF-1.4\n%%EOF\n").decode("ascii"),
            }
        )
        saved = self.env["documents.document"].search(
            [
                ("folder_id", "=", cert_folder.id),
                ("res_model", "=", "hr.resume.line"),
                ("res_id", "=", line.id),
            ]
        )
        self.assertEqual(len(saved), 1)
        self.assertTrue(saved.name.endswith(".pdf"))
