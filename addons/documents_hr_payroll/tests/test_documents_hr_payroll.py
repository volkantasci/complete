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
        access_vals = self.env["hr.payslip"]._get_document_vals_access_rights  # doc-pay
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
        # A draft-state print only attaches the PDF to the payslip; no employee
        # document is created until the payslip is validated.
        self.assertTrue(slip._generate_pdf())  # doc-pay
        self.assertFalse(slip._get_payslip_document())
        slip.action_payslip_done()
        self.assertEqual(slip.state, "validated")
        payroll_folder = employee.hr_employee_payroll_folder_id  # doc-pay
        self.assertTrue(payroll_folder)  # doc-pay
        document = slip._get_payslip_document()  # doc-pay
        self.assertTrue(
            document,
            "The payslip PDF must be archived as a document",  # doc-pay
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

    def _r11_make_payslip(self, employee, month=1, validate=False):
        company = self.env.company
        structure = self.env.ref("hr_payroll.structure_monthly_regular_pay")
        structure_type = self.env.ref("hr_payroll.structure_type_monthly")
        version = employee.version_ids[:1]
        if not version:
            version = self.env["hr.version"].create(
                {
                    "name": f"{employee.name} Contract",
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
                "date_from": date(2026, month, 1),
                "date_to": date(2026, month, 28),
                "company_id": company.id,
            }
        )
        slip.compute_sheet()
        if validate:
            slip.action_payslip_done()
        return slip

    def _r11_payroll_user(self):
        company = self.env.company
        return (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "R11 Payroll User",
                    "login": "r11_payroll_user",
                    "email": "r11.payroll@example.test",
                    "company_id": company.id,
                    "company_ids": [Command.set([company.id])],
                    "group_ids": [
                        Command.set(
                            [
                                self.env.ref("base.group_user").id,
                                self.env.ref("hr_payroll.group_hr_payroll_user").id,
                            ]
                        )
                    ],
                }
            )
        )

    def test_r11_resend_payslips_eligibility_warning_and_wizard_view(self):
        payroll_user = self._r11_payroll_user()
        employee = self.env["hr.employee"].create(
            {
                "name": "R11 Employee",
                "private_email": "r11.private@example.test",
                "work_email": "r11.work@example.test",
            }
        )
        draft = self._r11_make_payslip(employee, month=2, validate=False)
        # Printing a draft payslip attaches the PDF but files no employee document.
        self.assertTrue(draft._generate_pdf())
        self.assertFalse(draft._get_payslip_document())
        self.assertFalse(
            self.env["documents.document"]
            .sudo()
            .search_count([("res_model", "=", "hr.payslip"), ("res_id", "=", draft.id)])
        )
        validated = self._r11_make_payslip(employee, month=3, validate=True)
        self.assertEqual(validated.state, "validated")
        self.assertTrue(validated._get_payslip_document())
        action = employee.with_user(payroll_user).action_resend_payslips()
        self.assertEqual(action["res_model"], "hr.payslip.send.mail")
        self.assertEqual(action["view_mode"], "form")
        self.assertEqual(action["target"], "new")
        wizard_view = self.env.ref("documents_hr_payroll.hr_payslip_send_mail_view_form")
        self.assertEqual(action["views"], [(wizard_view.id, "form")])
        self.assertEqual(action["context"]["default_employee_id"], employee.id)
        self.assertEqual(action["context"]["default_payslip_ids"], [(6, 0, validated.ids)])
        # A non-payroll user cannot run the resend action.
        plain_user = (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "name": "R11 Plain",
                    "login": "r11_plain_user",
                    "email": "r11.plain@example.test",
                    "company_id": self.env.company.id,
                    "company_ids": [Command.set([self.env.company.id])],
                    "group_ids": [Command.set([self.env.ref("base.group_user").id])],
                }
            )
        )
        with self.assertRaises(UserError):
            employee.with_user(plain_user).action_resend_payslips()
        # An employee without any email gets the warning notification.
        no_email = self.env["hr.employee"].create(
            {"name": "R11 No Email", "private_email": False, "work_email": False}
        )
        warning = no_email.with_user(payroll_user).action_resend_payslips()
        self.assertEqual(warning["type"], "ir.actions.client")
        self.assertEqual(warning["tag"], "display_notification")
        self.assertEqual(warning["params"]["type"], "warning")
        self.assertEqual(warning["params"]["title"], "Resend All Payslips")
        # An employee with email but only draft payslips gets the no-valid-payslip warning.
        draft_only = self.env["hr.employee"].create(
            {
                "name": "R11 Draft Only",
                "private_email": "r11.draft@example.test",
                "work_email": False,
            }
        )
        self._r11_make_payslip(draft_only, month=4, validate=False)
        warning2 = draft_only.with_user(payroll_user).action_resend_payslips()
        self.assertEqual(warning2["tag"], "display_notification")
        self.assertEqual(warning2["params"]["type"], "warning")

    def test_r12_action_send_queues_standalone_mail_and_logs_note(self):
        company = self.env.company
        payroll_user = self._r11_payroll_user()
        employee_a = self.env["hr.employee"].create(
            {
                "name": "R12 Alice",
                "private_email": "r12.alice.private@example.test",
                "work_email": "r12.alice.work@example.test",
                "company_id": company.id,
            }
        )
        employee_b = self.env["hr.employee"].create(
            {
                "name": "R12 Bob",
                "private_email": False,
                "work_email": "r12.bob.work@example.test",
                "company_id": company.id,
            }
        )
        slip_a = self._r11_make_payslip(employee_a, month=5, validate=True)
        slip_b = self._r11_make_payslip(employee_b, month=5, validate=True)
        doc_a = slip_a._get_payslip_document()
        doc_b = slip_b._get_payslip_document()
        self.assertTrue(doc_a and doc_b)
        self.assertTrue(doc_a.access_token)
        mail_before = self.env["mail.mail"].sudo().search_count([])
        wizard = (
            self.env["hr.payslip.send.mail"]
            .with_user(payroll_user)
            .create(
                {
                    "payslip_ids": [Command.set((slip_a | slip_b).ids)],
                    "custom_comment": "Please review your payslip.",
                }
            )
        )
        wizard.action_send()
        mails = self.env["mail.mail"].sudo().search([], order="id desc", limit=10)
        new_mails = mails[: len(mails) - mail_before] if mail_before else mails
        self.assertEqual(len(new_mails), 2)
        by_email = {m.email_to: m for m in new_mails}
        self.assertIn("r12.alice.private@example.test", by_email)
        self.assertIn("r12.bob.work@example.test", by_email)
        alice_mail = by_email["r12.alice.private@example.test"]
        self.assertTrue(alice_mail.auto_delete)
        # The queued mail is standalone: not linked to the employee or payslip record.
        self.assertFalse(alice_mail.model)
        self.assertFalse(alice_mail.res_id)
        # The mail body carries the employee's payslip document link and the light
        # notification layout; the sent note lives in the payslip chatter.
        self.assertIn(doc_a.access_token, alice_mail.body_html or "")
        self.assertIn(
            "Your payslips are available in your employee documents", alice_mail.body_html or ""
        )
        self.assertNotIn(doc_b.access_token, alice_mail.body_html or "")
        bob_mail = by_email["r12.bob.work@example.test"]
        self.assertIn(doc_b.access_token, bob_mail.body_html or "")
        self.assertNotIn(doc_a.access_token, bob_mail.body_html or "")
        # The payslip chatter records the send note for each payslip.
        for slip in slip_a | slip_b:
            self.assertTrue(
                any(
                    "Payslip sent to the employee by email." in (m.body or "")
                    for m in slip.message_ids
                )
            )
        # Direct wizard send raises a user error listing employees without email.
        employee_c = self.env["hr.employee"].create(
            {
                "name": "R12 Charlie NoEmail",
                "private_email": False,
                "work_email": False,
                "company_id": company.id,
            }
        )
        slip_c = self._r11_make_payslip(employee_c, month=5, validate=True)
        mail_before = self.env["mail.mail"].sudo().search_count([])
        wizard2 = (
            self.env["hr.payslip.send.mail"]
            .with_user(payroll_user)
            .create({"payslip_ids": [Command.set((slip_a | slip_c).ids)]})
        )
        with self.assertRaises(UserError) as ctx:
            wizard2.action_send()
        self.assertIn("R12 Charlie NoEmail", str(ctx.exception))
        self.assertEqual(self.env["mail.mail"].sudo().search_count([]), mail_before)
