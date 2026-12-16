# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta  # doc-pay

from odoo import Command
from odoo.exceptions import UserError  # doc-pay
from odoo.tests.common import TransactionCase, tagged  # doc-pay


@tagged("post_install", "-at_install")
class PayrollDocumentsBridgeCase(TransactionCase):  # doc-pay
    def test_payroll_subfolder_created_and_protected(self):  # doc-pay
        employee = self.env["hr.employee"].create(  # doc-pay
            {"name": "Payroll Folder Employee"}  # doc-pay
        )
        main_folder = employee.hr_employee_folder_id  # doc-pay
        self.assertTrue(main_folder)  # doc-pay
        payroll_folder = employee.hr_employee_payroll_folder_id  # doc-pay
        self.assertTrue(payroll_folder)  # doc-pay
        self.assertEqual(payroll_folder.name, "Payroll")  # doc-pay
        self.assertEqual(payroll_folder.folder_id, main_folder)  # doc-pay
        reserved = employee._get_reserved_employee_subfolders()  # doc-pay
        self.assertIn("Payroll", reserved)  # doc-pay

    def test_payroll_folder_deletion_blocked(self):  # doc-pay
        employee = self.env["hr.employee"].create(  # doc-pay
            {"name": "Protected Payroll Employee"}  # doc-pay
        )
        payroll_folder = employee.hr_employee_payroll_folder_id  # doc-pay
        self.assertTrue(payroll_folder)  # doc-pay
        with self.assertRaises(UserError):  # doc-pay
            payroll_folder.unlink()

    def test_company_payroll_documents_group(self):  # doc-pay
        company = self.env.company
        self.assertTrue(company.documents_hr_payroll_group_id)  # doc-pay
        employee = self.env["hr.employee"].create(  # doc-pay
            {
                "name": "Group Grant Employee",  # doc-pay
                "company_id": company.id,
            }
        )
        folder = employee.hr_employee_payroll_folder_id  # doc-pay
        self.assertTrue(folder)
        group = company.documents_hr_payroll_group_id  # doc-pay
        grants = folder.access_ids.filtered(  # doc-pay
            lambda access: access.group_id == group  # doc-pay
        )
        self.assertTrue(grants)
        self.assertEqual(grants[0].role, "edit")  # doc-pay

    def test_payslip_document_access_rights_hooks(self):  # doc-pay
        access_vals = self.env[
            "hr.payslip"
        ]._get_document_vals_access_rights  # doc-pay
        self.assertEqual(
            access_vals(),
            {
                "access_internal": "none",
                "access_via_link": "view",
                "is_access_via_link_hidden": True,  # doc-pay
            },
        )

    def test_missing_contact_warning_seeded(self):  # doc-pay
        warning = self.env.ref(
            "documents_hr_payroll.hr_payroll_warning_employee_without_contact",  # doc-pay
            raise_if_not_found=False,
        )
        self.assertTrue(warning)
        self.assertEqual(warning.name, "Missing Contact Information")  # doc-pay

    def test_send_by_email_server_action_exists(self):  # doc-pay
        action = self.env.ref(
            "documents_hr_payroll.ir_actions_server_send_payslip_by_email",  # doc-pay
            raise_if_not_found=False,
        )
        self.assertTrue(action)
        self.assertEqual(action.name, "Send By Email")  # doc-pay

    def test_generate_pdf_archives_payroll_document_and_drive_shortcut(  # doc-pay
        self,
    ):
        company = self.env.company
        pdf_user = self.env["res.users"].create(  # doc-pay
            {
                "name": "Payslip PDF Archive User",  # doc-pay
                "login": "payslip_pdf_archive_user",  # doc-pay
                "email": "payslip.pdf.archive@example.test",  # doc-pay
                "company_id": company.id,
                "company_ids": [Command.set([company.id])],  # doc-pay
                "group_ids": [
                    Command.set([self.env.ref("base.group_user").id])  # doc-pay
                ],
            }
        )
        employee = self.env["hr.employee"].create(  # doc-pay
            {
                "name": "Payslip PDF Archive Employee",  # doc-pay
                "user_id": pdf_user.id,
                "company_id": company.id,
            }
        )
        structure = self.env.ref(
            "hr_payroll.structure_monthly_regular_pay"  # doc-pay
        )
        structure_type = self.env.ref(  # doc-pay
            "hr_payroll.structure_type_monthly"  # doc-pay
        )
        version = employee.version_ids[:1]  # doc-pay
        if not version:
            version = self.env["hr.version"].create(  # doc-pay
                {
                    "name": "Payslip PDF Archive Contract",  # doc-pay
                    "employee_id": employee.id,
                    "company_id": company.id,
                }
            )
        version.write(
            {
                "date_version": date(2026, 1, 1),  # doc-pay
                "contract_date_start": date(2026, 1, 1),  # doc-pay
                "wage": 3200.0,
                "structure_type_id": structure_type.id,  # doc-pay
            }
        )
        slip = self.env["hr.payslip"].create(  # doc-pay
            {
                "employee_id": employee.id,
                "version_id": version.id,
                "struct_id": structure.id,
                "date_from": date(2026, 1, 1),  # doc-pay
                "date_to": date(2026, 1, 1) + timedelta(days=30),  # doc-pay
                "company_id": company.id,
            }
        )
        self.assertTrue(slip._generate_pdf())  # doc-pay
        payroll_folder = employee.hr_employee_payroll_folder_id  # doc-pay
        self.assertTrue(payroll_folder)  # doc-pay
        document = slip._get_payslip_document()  # doc-pay
        self.assertTrue(
            document, "The payslip PDF must be archived as a document"  # doc-pay
        )
        self.assertEqual(document.folder_id, payroll_folder)  # doc-pay
        shortcuts = (
            self.env["documents.document"]  # doc-pay
            .sudo()
            .search(
                [
                    ("shortcut_document_id", "=", document.id),  # doc-pay
                    ("owner_id", "=", pdf_user.id),  # doc-pay
                ]
            )
        )
        self.assertTrue(
            shortcuts,
            "The archived payslip PDF must expose an employee My Drive shortcut",  # doc-pay
        )
