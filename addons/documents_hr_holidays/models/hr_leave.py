# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HubHrEmployeeHolidays(models.Model):
    _inherit = "hr.employee"

    def _get_linked_records(self) -> dict[str, set[int]]:
        linked = super()._get_linked_records()
        leave_ids = self.env["hr.leave"].sudo().search([("employee_id", "=", self.id)]).ids
        if leave_ids:
            linked.setdefault("hr.leave", set()).update(leave_ids)
        return linked


class HubHrLeave(models.Model):
    _name = "hr.leave"
    _inherit = ["hr.leave", "documents.mixin"]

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
