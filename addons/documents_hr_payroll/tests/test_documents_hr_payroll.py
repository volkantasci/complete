# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDocumentsHrPayroll(TransactionCase):
    def test_payroll_subfolder_created_and_protected(self):
        employee = self.env['hr.employee'].create({'name': 'Payroll Folder Employee'})
        main_folder = employee.hr_employee_folder_id
        self.assertTrue(main_folder)
        payroll_folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(payroll_folder)
        self.assertEqual(payroll_folder.name, 'Payroll')
        self.assertEqual(payroll_folder.folder_id, main_folder)
        reserved = employee._get_reserved_employee_subfolders()
        self.assertIn('Payroll', reserved)

    def test_payroll_folder_deletion_blocked(self):
        employee = self.env['hr.employee'].create({'name': 'Protected Payroll Employee'})
        payroll_folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(payroll_folder)
        with self.assertRaises(UserError):
            payroll_folder.unlink()

    def test_company_payroll_documents_group(self):
        company = self.env.company
        self.assertTrue(company.documents_hr_payroll_group_id)
        employee = self.env['hr.employee'].create(
            {
                'name': 'Group Grant Employee',
                'company_id': company.id,
            }
        )
        folder = employee.hr_employee_payroll_folder_id
        self.assertTrue(folder)
        group = company.documents_hr_payroll_group_id
        grants = folder.access_ids.filtered(lambda access: access.group_id == group)
        self.assertTrue(grants)
        self.assertEqual(grants[0].role, 'edit')

    def test_payslip_document_access_rights_hooks(self):
        access_vals = self.env['hr.payslip']._get_document_vals_access_rights
        self.assertEqual(
            access_vals(),
            {
                'access_internal': 'none',
                'access_via_link': 'view',
                'is_access_via_link_hidden': True,
            },
        )

    def test_missing_contact_warning_seeded(self):
        warning = self.env.ref(
            'documents_hr_payroll.hr_payroll_warning_employee_without_contact',
            raise_if_not_found=False,
        )
        self.assertTrue(warning)
        self.assertEqual(warning.name, 'Missing Contact Information')

    def test_send_by_email_server_action_exists(self):
        action = self.env.ref(
            'documents_hr_payroll.ir_actions_server_send_payslip_by_email',
            raise_if_not_found=False,
        )
        self.assertTrue(action)
        self.assertEqual(action.name, 'Send By Email')
