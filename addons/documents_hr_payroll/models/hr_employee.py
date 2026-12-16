# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields as odoo_fields  # doc-pay
from odoo import models as odoo_models  # doc-pay
from odoo.addons.documents_hr.models.res_company import (  # doc-pay
    _ensure_group_edit_grant,
)

_PAYROLL_FOLDER_GROUPS = (
    "base.group_system,hr_payroll.group_hr_payroll_user"  # doc-pay
)
_PAYROLL_SUBFOLDER_NAME = "Payroll"  # doc-pay


class PayrollDocsEmployeeExtension(odoo_models.Model):  # doc-pay
    _inherit = "hr.employee"

    hr_employee_payroll_folder_id = odoo_fields.Many2one(  # doc-pay
        comodel_name="documents.document",  # doc-pay
        string='Payroll Documents Folder',  # doc-pay
        copy=False,
        groups=_PAYROLL_FOLDER_GROUPS,  # doc-pay
        domain=[
            ("shortcut_document_id", "=", False),  # doc-pay
            ("type", "=", "folder"),
        ],
    )

    def _get_reserved_employee_subfolders(self):  # doc-pay
        reserved = set(super()._get_reserved_employee_subfolders())  # doc-pay
        reserved.add(_PAYROLL_SUBFOLDER_NAME)  # doc-pay
        return reserved

    def _generate_employee_documents_folders(  # doc-pay
        self, skip_subfolders=False
    ):
        super()._generate_employee_documents_folders(  # doc-pay
            skip_subfolders=skip_subfolders  # doc-pay
        )
        self._ensure_payroll_subfolders()  # doc-pay

    def _ensure_payroll_subfolders(self):  # doc-pay
        """Create the protected private Payroll subfolder inside each employee directory."""
        doc_env = self.env["documents.document"]  # doc-pay
        doc_sudo = doc_env.sudo().with_context(  # doc-pay
            documents_skip_audit=True, no_document=True  # doc-pay
        )
        for emp in self.sudo():
            root = emp.hr_employee_folder_id  # doc-pay
            if not root:
                continue
            company = emp.company_id or self.env.company  # doc-pay
            folder = doc_sudo.search(
                [
                    ("folder_id", "=", root.id),  # doc-pay
                    ("name", "=", _PAYROLL_SUBFOLDER_NAME),  # doc-pay
                    ("type", "=", "folder"),
                    ("active", "!=", False),
                ],
                limit=1,
            )
            if not folder:
                folder = doc_sudo.create(
                    {
                        "name": _PAYROLL_SUBFOLDER_NAME,  # doc-pay
                        "type": "folder",
                        "folder_id": root.id,
                        "sequence": 5,
                        "access_internal": "none",
                        "access_via_link": "none",
                        "is_access_via_link_hidden": True,  # doc-pay
                        "company_id": company.id,
                        "owner_id": False,
                    }
                )
            payroll_group = company.documents_hr_payroll_group_id  # doc-pay
            if payroll_group:
                _ensure_group_edit_grant(
                    self.env, folder, payroll_group  # doc-pay
                )
            emp.with_context(skip_emp_folder_rename=True).write(  # doc-pay
                {"hr_employee_payroll_folder_id": folder.id}  # doc-pay
            )

    def _get_linked_records(self):  # doc-pay
        mapping = super()._get_linked_records()  # doc-pay
        self.ensure_one()
        mapping.setdefault("hr.payslip", set()).add(self.id)  # doc-pay
        return mapping

    def action_resend_payslips(self):  # doc-pay
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",  # doc-pay
            "name": self.env._('Resend All Payslips'),  # doc-pay
            "res_model": "hr.payslip.send.mail",  # doc-pay
            "view_mode": "form",
            "target": "new",
            "context": {
                "active_model": "hr.employee",  # doc-pay
                "active_id": self.id,
                "default_employee_id": self.id,  # doc-pay
            },
        }
