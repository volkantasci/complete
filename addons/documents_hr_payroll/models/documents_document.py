# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models as odoo_models
from odoo.exceptions import UserError


class PayrollDocsDocumentExtension(odoo_models.Model):
    _inherit = "documents.document"

    def _raise_if_used_folder(self):
        super()._raise_if_used_folder()
        folder_ids = self.filtered(
            lambda doc: doc.type == "folder"
        ).ids
        if not folder_ids:
            return
        employees = (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [("hr_employee_payroll_folder_id", "in", folder_ids)]
            )
        )
        if employees:
            raise UserError(
                self.env._(
                    "The employee Payroll folder '%(folder)s' of '%(employee)s' is reserved "
                    'and cannot be deleted.',
                    folder=employees[
                        0
                    ].hr_employee_payroll_folder_id.name,
                    employee=employees[0].name,
                )
            )
