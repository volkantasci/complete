# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)


class PayrollDocsPayslipExtension(odoo_models.Model):  # doc-pay
    _name = "hr.payslip"
    _inherit = ["hr.payslip", "documents.mixin"]  # doc-pay

    document_access_url = odoo_fields.Char(  # doc-pay
        string='Permanent Document Link',  # doc-pay
        compute="_compute_document_access_url",  # doc-pay
    )

    def _get_payslip_document(self):  # doc-pay
        self.ensure_one()
        return (
            self.env["documents.document"]  # doc-pay
            .sudo()
            .search(
                [
                    ("res_model", "=", self._name),  # doc-pay
                    ("res_id", "=", self.id),
                    ("type", "!=", "folder"),
                ],
                limit=1,
            )
        )

    @odoo_api.depends("state")
    def _compute_document_access_url(self):  # doc-pay
        doc_sudo = self.env["documents.document"].sudo()  # doc-pay
        for slip in self:
            document = doc_sudo.search(
                [
                    ("res_model", "=", slip._name),  # doc-pay
                    ("res_id", "=", slip.id),
                    ("type", "!=", "folder"),
                ],
                limit=1,
            )
            if document and document.access_token:  # doc-pay
                slip.document_access_url = (  # doc-pay
                    f"/documents/{document.access_token}"  # doc-pay
                )
            else:
                slip.document_access_url = False  # doc-pay

    def _check_create_documents(self):  # doc-pay
        self.ensure_one()
        # Draft prints stay attached to the payslip messages; the employee
        # document is only filed once the payslip is validated or paid.
        if self.state not in ("validated", "paid"):
            return False
        employee = self.employee_id.sudo()  # doc-pay
        if employee and not employee.hr_employee_payroll_folder_id:  # doc-pay
            employee._generate_employee_documents_folders()  # doc-pay
        return bool(
            employee and employee.hr_employee_payroll_folder_id  # doc-pay
        )

    def _get_document_folder(self):  # doc-pay
        self.ensure_one()
        return self.employee_id.sudo().hr_employee_payroll_folder_id  # doc-pay

    def _get_document_vals_access_rights(self):  # doc-pay
        return {
            "access_internal": "none",
            "access_via_link": "view",
            "is_access_via_link_hidden": True,  # doc-pay
        }

    def _get_document_members(self):  # doc-pay
        self.ensure_one()
        employee = self.employee_id.sudo()  # doc-pay
        partner = (
            employee.work_contact_id or employee.user_id.partner_id  # doc-pay
        )
        return {partner.id: "view"} if partner else {}  # doc-pay

    def action_payslip_done(self):  # doc-pay
        """Archive the validated payslip PDF once validation completes."""
        outcome = super().action_payslip_done()
        for slip in self:  # doc-pay
            if slip.state in ("validated", "paid") and not slip._get_payslip_document():
                slip._generate_pdf()
        return outcome

    def _pdf_post_create(self, pdf_content=None, filename=None):  # doc-pay
        """Archive the payslip PDF in the Payroll folder and create My Drive shortcuts.

        ``hr_payroll`` calls this hook with the rendered PDF bytes and file name. The
        PDF attachment is normally centralized by the ``documents`` bridge at creation
        time; this method makes sure the Payroll folder document exists and is linked
        even when the attachment was created with document creation disabled.
        """
        outcome = super()._pdf_post_create(pdf_content, filename)  # doc-pay
        doc_model = self.env["documents.document"].sudo()  # doc-pay
        for slip in self.sudo():
            if slip.state not in ("validated", "paid"):
                # A draft-state print only attaches the PDF to the payslip; the
                # employee document is filed after validation.
                continue
            employee = slip.employee_id
            if not employee:
                continue
            folder = slip._get_document_folder()  # doc-pay
            if not folder:
                employee._generate_employee_documents_folders()  # doc-pay
                folder = slip._get_document_folder()  # doc-pay
            if not folder:
                continue
            document = slip._get_payslip_document()  # doc-pay
            if not document:
                attachment = (
                    self.env["ir.attachment"]
                    .sudo()
                    .search(
                        [
                            ("res_model", "=", slip._name),  # doc-pay
                            ("res_id", "=", slip.id),
                            ("mimetype", "=", "application/pdf"),  # doc-pay
                        ],
                        order="id desc",
                        limit=1,
                    )
                )
                if attachment:
                    document = slip._get_payslip_document()  # doc-pay
                if not attachment and pdf_content:  # doc-pay
                    attachment = self.env["ir.attachment"].sudo().create(  # doc-pay
                        {
                            "name": filename
                            or f"{slip.name or 'payslip'}.pdf",  # doc-pay
                            "raw": pdf_content,
                            "res_model": slip._name,
                            "res_id": slip.id,
                            "mimetype": "application/pdf",  # doc-pay
                        }
                    )
                    document = slip._get_payslip_document()  # doc-pay
                if attachment and not document:  # doc-pay
                    document = doc_model.create(  # doc-pay
                        {
                            "name": attachment.name
                            or filename
                            or slip.display_name,
                            "type": "binary",
                            "attachment_id": attachment.id,  # doc-pay
                            "folder_id": folder.id,
                            "res_model": slip._name,
                            "res_id": slip.id,
                            "access_internal": "none",
                            "access_via_link": "view",
                            "is_access_via_link_hidden": True,  # doc-pay
                            "company_id": slip.company_id.id,  # doc-pay
                        }
                    )
            if document and document.folder_id != folder:  # doc-pay
                document.with_context(no_document=True).write(  # doc-pay
                    {"folder_id": folder.id}
                )
        self._create_employee_drive_shortcuts()  # doc-pay
        return outcome

    def _create_employee_drive_shortcuts(self):  # doc-pay
        """Shortcut each archived payslip PDF into the employee personal Drive."""
        doc_sudo = self.env["documents.document"].sudo()  # doc-pay
        for slip in self.sudo():
            document = slip._get_payslip_document()  # doc-pay
            employee = slip.employee_id
            if not document or not employee or not employee.user_id:  # doc-pay
                continue
            already = doc_sudo.search_count(  # doc-pay
                [
                    ("shortcut_document_id", "=", document.id),  # doc-pay
                    ("owner_id", "=", employee.user_id.id),  # doc-pay
                ]
            )
            if already:
                continue
            drive = doc_sudo.search(
                [
                    ("type", "=", "folder"),
                    ("folder_id", "=", False),
                    ("owner_id", "=", employee.user_id.id),  # doc-pay
                ],
                limit=1,
            )
            doc_sudo.create(
                {
                    "name": document.name,
                    "folder_id": drive.id if drive else False,  # doc-pay
                    "shortcut_document_id": document.id,  # doc-pay
                    "owner_id": employee.user_id.id,  # doc-pay
                    "company_id": document.company_id.id,  # doc-pay
                }
            )

    def action_resend_payslips(self, notify=False):  # doc-pay
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  # doc-pay
            "name": self.env._('Send By Email'),  # doc-pay
            "res_model": "hr.payslip.send.mail",  # doc-pay
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "hr.payslip",  # doc-pay
                "active_id": self.id,
                "default_payslip_ids": [(4, self.id)],  # doc-pay
                "default_notify": notify,
            },
        }

    def action_open_payroll_folder(self):  # doc-pay
        self.ensure_one()
        folder = self._get_document_folder()  # doc-pay
        if not folder:
            return self.env.ref("documents.document_action")  # doc-pay
        return {
            "type": "ir.actions.act_window",  # doc-pay
            "name": self.env._('Payroll Documents'),  # doc-pay
            "res_model": "documents.document",  # doc-pay
            "view_mode": "kanban,list",
            "domain": [("folder_id", "child_of", folder.id)],  # doc-pay
            "context": {"default_folder_id": folder.id},  # doc-pay
        }
