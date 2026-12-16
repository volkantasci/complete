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


class PayrollDocsPayslipExtension(odoo_models.Model):
    _name = "hr.payslip"
    _inherit = ["hr.payslip", "documents.mixin"]

    document_access_url = odoo_fields.Char(
        string='Permanent Document Link',
        compute="_compute_document_access_url",
    )

    def _get_payslip_document(self):
        self.ensure_one()
        return (
            self.env["documents.document"]
            .sudo()
            .search(
                [
                    ("res_model", "=", self._name),
                    ("res_id", "=", self.id),
                    ("type", "!=", "folder"),
                ],
                limit=1,
            )
        )

    @odoo_api.depends("state")
    def _compute_document_access_url(self):
        doc_sudo = self.env["documents.document"].sudo()
        for slip in self:
            document = doc_sudo.search(
                [
                    ("res_model", "=", slip._name),
                    ("res_id", "=", slip.id),
                    ("type", "!=", "folder"),
                ],
                limit=1,
            )
            if document and document.access_token:
                slip.document_access_url = (
                    f"/documents/{document.access_token}"
                )
            else:
                slip.document_access_url = False

    def _check_create_documents(self):
        self.ensure_one()
        employee = self.employee_id.sudo()
        if employee and not employee.hr_employee_payroll_folder_id:
            employee._generate_employee_documents_folders()
        return bool(
            employee and employee.hr_employee_payroll_folder_id
        )

    def _get_document_folder(self):
        self.ensure_one()
        return self.employee_id.sudo().hr_employee_payroll_folder_id

    def _get_document_vals_access_rights(self):
        return {
            "access_internal": "none",
            "access_via_link": "view",
            "is_access_via_link_hidden": True,
        }

    def _get_document_members(self):
        self.ensure_one()
        employee = self.employee_id.sudo()
        partner = (
            employee.work_contact_id or employee.user_id.partner_id
        )
        return {partner.id: "view"} if partner else {}

    def _pdf_post_create(self, pdf_content=None, filename=None):
        """Archive the payslip PDF in the Payroll folder and create My Drive shortcuts.

        ``hr_payroll`` calls this hook with the rendered PDF bytes and file name. The
        PDF attachment is normally centralized by the ``documents`` bridge at creation
        time; this method makes sure the Payroll folder document exists and is linked
        even when the attachment was created with document creation disabled.
        """
        outcome = super()._pdf_post_create(pdf_content, filename)
        doc_model = self.env["documents.document"].sudo()
        for slip in self.sudo():
            employee = slip.employee_id
            if not employee:
                continue
            folder = slip._get_document_folder()
            if not folder:
                employee._generate_employee_documents_folders()
                folder = slip._get_document_folder()
            if not folder:
                continue
            document = slip._get_payslip_document()
            if not document:
                attachment = (
                    self.env["ir.attachment"]
                    .sudo()
                    .search(
                        [
                            ("res_model", "=", slip._name),
                            ("res_id", "=", slip.id),
                            ("mimetype", "=", "application/pdf"),
                        ],
                        order="id desc",
                        limit=1,
                    )
                )
                if attachment:
                    document = slip._get_payslip_document()
                if not attachment and pdf_content:
                    attachment = self.env["ir.attachment"].sudo().create(
                        {
                            "name": filename
                            or f"{slip.name or 'payslip'}.pdf",
                            "raw": pdf_content,
                            "res_model": slip._name,
                            "res_id": slip.id,
                            "mimetype": "application/pdf",
                        }
                    )
                    document = slip._get_payslip_document()
                if attachment and not document:
                    document = doc_model.create(
                        {
                            "name": attachment.name
                            or filename
                            or slip.display_name,
                            "type": "binary",
                            "attachment_id": attachment.id,
                            "folder_id": folder.id,
                            "res_model": slip._name,
                            "res_id": slip.id,
                            "access_internal": "none",
                            "access_via_link": "view",
                            "is_access_via_link_hidden": True,
                            "company_id": slip.company_id.id,
                        }
                    )
            if document and document.folder_id != folder:
                document.with_context(no_document=True).write(
                    {"folder_id": folder.id}
                )
        self._create_employee_drive_shortcuts()
        return outcome

    def _create_employee_drive_shortcuts(self):
        """Shortcut each archived payslip PDF into the employee personal Drive."""
        doc_sudo = self.env["documents.document"].sudo()
        for slip in self.sudo():
            document = slip._get_payslip_document()
            employee = slip.employee_id
            if not document or not employee or not employee.user_id:
                continue
            already = doc_sudo.search_count(
                [
                    ("shortcut_document_id", "=", document.id),
                    ("owner_id", "=", employee.user_id.id),
                ]
            )
            if already:
                continue
            drive = doc_sudo.search(
                [
                    ("type", "=", "folder"),
                    ("folder_id", "=", False),
                    ("owner_id", "=", employee.user_id.id),
                ],
                limit=1,
            )
            doc_sudo.create(
                {
                    "name": document.name,
                    "folder_id": drive.id if drive else False,
                    "shortcut_document_id": document.id,
                    "owner_id": employee.user_id.id,
                    "company_id": document.company_id.id,
                }
            )

    def action_resend_payslips(self, notify=False):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Send By Email'),
            "res_model": "hr.payslip.send.mail",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "hr.payslip",
                "active_id": self.id,
                "default_payslip_ids": [(4, self.id)],
                "default_notify": notify,
            },
        }

    def action_open_payroll_folder(self):
        self.ensure_one()
        folder = self._get_document_folder()
        if not folder:
            return self.env.ref("documents.document_action")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Payroll Documents'),
            "res_model": "documents.document",
            "view_mode": "kanban,list",
            "domain": [("folder_id", "child_of", folder.id)],
            "context": {"default_folder_id": folder.id},
        }
