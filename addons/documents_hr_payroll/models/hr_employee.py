# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields
from odoo import models as odoo_models
from odoo.addons.documents_hr.models.res_company import (
    _ensure_group_edit_grant,
)

_PAYROLL_FOLDER_GROUPS = (
    "base.group_system,hr_payroll.group_hr_payroll_user"
)
_PAYROLL_SUBFOLDER_NAME = "Payroll"


class PayrollDocsEmployeeExtension(odoo_models.Model):
    _inherit = "hr.employee"

    hr_employee_payroll_folder_id = odoo_fields.Many2one(
        comodel_name="documents.document",
        string='Payroll Documents Folder',
        copy=False,
        groups=_PAYROLL_FOLDER_GROUPS,
        domain=[
            ("shortcut_document_id", "=", False),
            ("type", "=", "folder"),
        ],
    )

    def _get_reserved_employee_subfolders(self):
        reserved = set(super()._get_reserved_employee_subfolders())
        reserved.add(_PAYROLL_SUBFOLDER_NAME)
        return reserved

    def _generate_employee_documents_folders(
        self, skip_subfolders=False
    ):
        super()._generate_employee_documents_folders(
            skip_subfolders=skip_subfolders
        )
        self._ensure_payroll_subfolders()

    def _ensure_payroll_subfolders(self):
        """Create the protected private Payroll subfolder inside each employee directory."""
        doc_env = self.env["documents.document"]
        doc_sudo = doc_env.sudo().with_context(
            documents_skip_audit=True, no_document=True
        )
        for emp in self.sudo():
            root = emp.hr_employee_folder_id
            if not root:
                continue
            company = emp.company_id or self.env.company
            folder = doc_sudo.search(
                [
                    ("folder_id", "=", root.id),
                    ("name", "=", _PAYROLL_SUBFOLDER_NAME),
                    ("type", "=", "folder"),
                    ("active", "!=", False),
                ],
                limit=1,
            )
            if not folder:
                folder = doc_sudo.create(
                    {
                        "name": _PAYROLL_SUBFOLDER_NAME,
                        "type": "folder",
                        "folder_id": root.id,
                        "sequence": 5,
                        "access_internal": "none",
                        "access_via_link": "none",
                        "is_access_via_link_hidden": True,
                        "company_id": company.id,
                        "owner_id": False,
                    }
                )
            payroll_group = company.documents_hr_payroll_group_id
            if payroll_group:
                _ensure_group_edit_grant(
                    self.env, folder, payroll_group
                )
            emp.with_context(skip_emp_folder_rename=True).write(
                {"hr_employee_payroll_folder_id": folder.id}
            )

    def _get_linked_records(self):
        mapping = super()._get_linked_records()
        self.ensure_one()
        mapping.setdefault("hr.payslip", set()).add(self.id)
        return mapping

    def action_resend_payslips(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Resend All Payslips'),
            "res_model": "hr.payslip.send.mail",
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "hr.employee",
                "active_id": self.id,
                "default_employee_id": self.id,
            },
        }
