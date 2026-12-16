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


class PayrollDocsDeclarationBridge(odoo_models.AbstractModel):
    _inherit = "hr.payroll.declaration.mixin"

    def action_see_documents(self):
        self.ensure_one()
        if hasattr(self, "action_open_documents"):
            return self.action_open_documents()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Documents'),
            "res_model": "documents.document",
            "view_mode": "kanban,list",
            "domain": [
                ("res_model", "=", self._name),
                ("res_id", "in", self.ids),
            ],
        }


class PayrollDocsEmployeeDeclaration(odoo_models.Model):
    _inherit = "hr.payroll.employee.declaration"

    state = odoo_fields.Selection(
        selection_add=[
            ("pdf_to_post", "PDF to Post"),
            ("pdf_posted", "PDF Posted"),
        ],
    )
    document_id = odoo_fields.Many2one(
        "documents.document",
        string='Posted Document',
        copy=False,
    )
    pdf_to_post = odoo_fields.Boolean(
        string='Post PDF to Documents',
        default=False,
    )
    documents_count = odoo_fields.Integer(
        string='Documents',
        compute="_compute_documents_count",
    )

    @odoo_api.depends("document_id", "pdf_file")
    def _compute_documents_count(self):
        Doc = self.env["documents.document"].sudo()
        for declaration in self:
            declaration.documents_count = Doc.search_count(
                [
                    ("res_model", "=", declaration._name),
                    ("res_id", "=", declaration.id),
                    ("type", "!=", "folder"),
                ]
            )

    def action_see_documents(self):
        self.ensure_one()
        if self.document_id:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._('Documents'),
                "res_model": "documents.document",
                "view_mode": "kanban,list",
                "res_id": self.document_id.id,
            }
        return super().action_see_documents()

    def action_post_in_documents(self):
        self.ensure_one()
        if (
            self.state == "pdf_posted"
            and self.document_id
            and not self.pdf_to_post
        ):
            return {
                "type": "ir.actions.act_window",
                "name": self.env._('Overwrite Posted Declaration'),
                "res_model": "payroll.overwrite.employee.declaration",
                "view_mode": "form",
                "target": "new",
                "context": {
                    "active_model": self._name,
                    "active_id": self.id,
                    "default_declaration_ids": [(4, self.id)],
                },
            }
        self.write({"pdf_to_post": True})
        self._post_pdf_in_documents()
        return {"type": "ir.actions.act_window_close"}

    def _post_pdf_in_documents(self):
        """Archive the generated declaration PDF in the employee Payroll folder."""
        Doc = self.env["documents.document"].sudo()
        Attachment = self.env["ir.attachment"].sudo()
        for declaration in self.sudo():
            pdf = declaration.pdf_file
            employee = declaration.employee_id
            if not pdf or not employee:
                continue
            folder = employee.hr_employee_payroll_folder_id
            if not folder:
                employee._generate_employee_documents_folders()
                folder = employee.hr_employee_payroll_folder_id
            if not folder:
                continue
            attachment = Attachment.create(
                {
                    "name": declaration.pdf_filename
                    or f"{employee.name} Declaration.pdf",
                    "raw": pdf,
                    "res_model": declaration._name,
                    "res_id": declaration.id,
                    "mimetype": "application/pdf",
                }
            )
            document = Doc.search(
                [
                    ("res_model", "=", declaration._name),
                    ("res_id", "=", declaration.id),
                    ("type", "!=", "folder"),
                ],
                limit=1,
            )
            if not document:
                document = Doc.create(
                    {
                        "name": attachment.name,
                        "type": "binary",
                        "attachment_id": attachment.id,
                        "folder_id": folder.id,
                        "res_model": declaration._name,
                        "res_id": declaration.id,
                        "access_internal": "none",
                        "access_via_link": "view",
                        "is_access_via_link_hidden": True,
                        "company_id": declaration.company_id.id,
                    }
                )
            declaration.write(
                {
                    "document_id": document.id,
                    "state": "pdf_posted",
                    "pdf_to_post": False,
                }
            )
