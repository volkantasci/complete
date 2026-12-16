# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class PayrollDocumentsBridgeCase(TransactionCase):
    def test_payroll_subfolder_created_and_protected(self):
        employee = self.env["hr.employee"].create(
            {"name": "Payroll Folder Employee"}
        )
        main_folder = employee.hr_employee_folder_id
        self.assertTrue(main_folder)
        payroll_folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(payroll_folder)
        self.assertEqual(payroll_folder.name, "Payroll")
        self.assertEqual(payroll_folder.folder_id, main_folder)
        reserved = employee._get_reserved_employee_subfolders()
        self.assertIn("Payroll", reserved)

    def test_payroll_folder_deletion_blocked(self):
        employee = self.env["hr.employee"].create(
            {"name": "Protected Payroll Employee"}
        )
        payroll_folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(payroll_folder)
        with self.assertRaises(UserError):
            payroll_folder.unlink()

    def test_company_payroll_documents_group(self):
        company = self.env.company
        self.assertTrue(company.documents_hr_payroll_group_id)
        employee = self.env["hr.employee"].create(
            {
                "name": "Group Grant Employee",
                "company_id": company.id,
            }
        )
        folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(folder)
        group = company.documents_hr_payroll_group_id
        grants = folder.access_ids.filtered(
            lambda access: access.group_id == group
        )
        self.assertTrue(grants)
        self.assertEqual(grants[0].role, "edit")

    def test_payslip_document_access_rights_hooks(self):
        access_vals = self.env[
            "hr.payslip"
        ]._get_document_vals_access_rights
        self.assertEqual(
            access_vals(),
            {
                "access_internal": "none",
                "access_via_link": "view",
                "is_access_via_link_hidden": True,
            },
        )

    def test_missing_contact_warning_seeded(self):
        warning = self.env.ref(
            "documents_hr_payroll.hr_payroll_warning_employee_without_contact",
            raise_if_not_found=False,
        )
        self.assertTrue(warning)
        self.assertEqual(warning.name, "Missing Contact Information")

    def test_send_by_email_server_action_exists(self):
        action = self.env.ref(
            "documents_hr_payroll.ir_actions_server_send_payslip_by_email",
            raise_if_not_found=False,
        )
        self.assertTrue(action)
        self.assertEqual(action.name, "Send By Email")

    def test_generate_pdf_archives_payroll_document_and_drive_shortcut(
        self,
    ):
        company = self.env.company
        pdf_user = self.env["res.users"].create(
            {
                "name": "Payslip PDF Archive User",
                "login": "payslip_pdf_archive_user",
                "email": "payslip.pdf.archive@example.test",
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],
                "group_ids": [
                    Command.set([self.env.ref("base.group_user").id])
                ],
            }
        )
        employee = self.env["hr.employee"].create(
            {
                "name": "Payslip PDF Archive Employee",
                "user_id": pdf_user.id,
                "company_id": company.id,
            }
        )
        structure = self.env.ref(
            "hr_payroll.structure_monthly_regular_pay"
        )
        structure_type = self.env.ref(
            "hr_payroll.structure_type_monthly"
        )
        version = employee.version_ids[:1]
        if not version:
            version = self.env["hr.version"].create(
                {
                    "name": "Payslip PDF Archive Contract",
                    "employee_id": employee.id,
                    "company_id": company.id,
                }
            )
        version.write(
            {
                "date_version": date(2026, 1, 1),
                "contract_date_start": date(2026, 1, 1),
                "wage": 3200.0,
                "structure_type_id": structure_type.id,
            }
        )
        slip = self.env["hr.payslip"].create(
            {
                "employee_id": employee.id,
                "version_id": version.id,
                "struct_id": structure.id,
                "date_from": date(2026, 1, 1),
                "date_to": date(2026, 1, 1) + timedelta(days=30),
                "company_id": company.id,
            }
        )
        self.assertTrue(slip._generate_pdf())
        payroll_folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(payroll_folder)
        document = slip._get_payslip_document()
        self.assertTrue(
            document, "The payslip PDF must be archived as a document"
        )
        self.assertEqual(document.folder_id, payroll_folder)
        shortcuts = (
            self.env["documents.document"]
            .sudo()
            .search(
                [
                    ("shortcut_document_id", "=", document.id),
                    ("owner_id", "=", pdf_user.id),
                ]
            )
        )
        self.assertTrue(
            shortcuts,
            "The archived payslip PDF must expose an employee My Drive shortcut",
        )
