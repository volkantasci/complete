# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models as odoo_models  # doc-pay
from odoo.exceptions import UserError  # doc-pay


class PayrollDocsDocumentExtension(odoo_models.Model):  # doc-pay
    _inherit = "documents.document"  # doc-pay

    def _raise_if_used_folder(self):  # doc-pay
        super()._raise_if_used_folder()  # doc-pay
        folder_ids = self.filtered(
            lambda doc: doc.type == "folder"  # doc-pay
        ).ids
        if not folder_ids:
            return
        employees = (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)  # doc-pay
            .search(
                [("hr_employee_payroll_folder_id", "in", folder_ids)]  # doc-pay
            )
        )
        if employees:
            raise UserError(
                self.env._(
                    "The employee Payroll folder '%(folder)s' of '%(employee)s' is reserved "
                    'and cannot be deleted.',
                    folder=employees[
                        0
                    ].hr_employee_payroll_folder_id.name,  # doc-pay
                    employee=employees[0].name,
                )
            )
