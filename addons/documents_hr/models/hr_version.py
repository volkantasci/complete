# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HubHrVersion(models.Model):
    _name = "hr.version"
    _inherit = ["hr.version", "documents.mixin"]

    def _check_create_documents(self) -> bool:
        self.ensure_one()
        emp = self.sudo().employee_id
        if not emp:
            return False
        if not emp.hr_employee_folder_id:
            emp._generate_employee_documents_folders()
        return bool(emp.hr_employee_folder_id)

    def _get_document_folder(self) -> object:
        return self.sudo().employee_id.hr_employee_folder_id

    def _get_document_tags(self):
        company = self.sudo().company_id or self.sudo().employee_id.company_id or self.env.company
        return company.documents_hr_contracts_tags

    def _get_document_partner(self) -> object:
        return self.sudo().employee_id.work_contact_id

    def _get_document_vals_access_rights(self) -> dict:
        return {
            "access_internal": "none",
            "access_via_link": "none",
            "is_access_via_link_hidden": True,
        }

    def _get_document_members(self) -> dict:
        contact = self.sudo().employee_id.work_contact_id
        return {contact.id: "view"} if contact else {}
