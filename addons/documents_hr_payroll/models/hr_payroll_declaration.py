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


class PayrollDocsDeclarationBridge(odoo_models.AbstractModel):  # doc-pay
    _inherit = "hr.payroll.declaration.mixin"  # doc-pay

    def action_see_documents(self):  # doc-pay
        self.ensure_one()
        if hasattr(self, "action_open_documents"):  # doc-pay
            return self.action_open_documents()  # doc-pay
        return {
            "type": "ir.actions.act_window",  # doc-pay
            "name": self.env._('Documents'),  # doc-pay
            "res_model": "documents.document",  # doc-pay
            "view_mode": "kanban,list",
            "domain": [
                ("res_model", "=", self._name),  # doc-pay
                ("res_id", "in", self.ids),
            ],
        }


class PayrollDocsEmployeeDeclaration(odoo_models.Model):  # doc-pay
    _inherit = "hr.payroll.employee.declaration"  # doc-pay

    state = odoo_fields.Selection(  # doc-pay
        selection_add=[
            ("pdf_to_post", "PDF to Post"),  # doc-pay
            ("pdf_posted", "PDF Posted"),  # doc-pay
        ],
    )
    document_id = odoo_fields.Many2one(  # doc-pay
        "documents.document",
        string='Posted Document',
        copy=False,
    )
    pdf_to_post = odoo_fields.Boolean(  # doc-pay
        string='Post PDF to Documents',  # doc-pay
        default=False,
    )
    documents_count = odoo_fields.Integer(  # doc-pay
        string='Documents',
        compute="_compute_documents_count",  # doc-pay
    )

    @odoo_api.depends("document_id", "pdf_file")
    def _compute_documents_count(self):  # doc-pay
        Doc = self.env["documents.document"].sudo()  # doc-pay
        for declaration in self:
            declaration.documents_count = Doc.search_count(  # doc-pay
                [
                    ("res_model", "=", declaration._name),  # doc-pay
                    ("res_id", "=", declaration.id),  # doc-pay
                    ("type", "!=", "folder"),
                ]
            )

    def action_see_documents(self):  # doc-pay
        self.ensure_one()
        if self.document_id:
            return {
                "type": "ir.actions.act_window",  # doc-pay
                "name": self.env._('Documents'),  # doc-pay
                "res_model": "documents.document",  # doc-pay
                "view_mode": "kanban,list",
                "res_id": self.document_id.id,  # doc-pay
            }
        return super().action_see_documents()  # doc-pay

    def action_post_in_documents(self):  # doc-pay
        self.ensure_one()
        if (
            self.state == "pdf_posted"
            and self.document_id
            and not self.pdf_to_post
        ):
            return {
                "type": "ir.actions.act_window",  # doc-pay
                "name": self.env._('Overwrite Posted Declaration'),  # doc-pay
                "res_model": "payroll.overwrite.employee.declaration",  # doc-pay
                "view_mode": "form",
                "target": "new",
                "context": {
                    "active_model": self._name,
                    "active_id": self.id,
                    "default_declaration_ids": [(4, self.id)],  # doc-pay
                },
            }
        self.write({"pdf_to_post": True})  # doc-pay
        self._post_pdf_in_documents()  # doc-pay
        return {"type": "ir.actions.act_window_close"}  # doc-pay

    def _post_pdf_in_documents(self):  # doc-pay
        """Archive the generated declaration PDF in the employee Payroll folder."""
        Doc = self.env["documents.document"].sudo()  # doc-pay
        Attachment = self.env["ir.attachment"].sudo()  # doc-pay
        for declaration in self.sudo():  # doc-pay
            pdf = declaration.pdf_file
            employee = declaration.employee_id  # doc-pay
            if not pdf or not employee:
                continue
            folder = employee.hr_employee_payroll_folder_id  # doc-pay
            if not folder:
                employee._generate_employee_documents_folders()  # doc-pay
                folder = employee.hr_employee_payroll_folder_id  # doc-pay
            if not folder:
                continue
            attachment = Attachment.create(  # doc-pay
                {
                    "name": declaration.pdf_filename  # doc-pay
                    or f"{employee.name} Declaration.pdf",  # doc-pay
                    "raw": pdf,
                    "res_model": declaration._name,  # doc-pay
                    "res_id": declaration.id,
                    "mimetype": "application/pdf",  # doc-pay
                }
            )
            document = Doc.search(
                [
                    ("res_model", "=", declaration._name),  # doc-pay
                    ("res_id", "=", declaration.id),  # doc-pay
                    ("type", "!=", "folder"),
                ],
                limit=1,
            )
            if not document:
                document = Doc.create(
                    {
                        "name": attachment.name,
                        "type": "binary",
                        "attachment_id": attachment.id,  # doc-pay
                        "folder_id": folder.id,
                        "res_model": declaration._name,  # doc-pay
                        "res_id": declaration.id,
                        "access_internal": "none",
                        "access_via_link": "view",
                        "is_access_via_link_hidden": True,  # doc-pay
                        "company_id": declaration.company_id.id,  # doc-pay
                    }
                )
            declaration.write(
                {
                    "document_id": document.id,
                    "state": "pdf_posted",
                    "pdf_to_post": False,
                }
            )
