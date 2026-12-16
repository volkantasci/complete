# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import fields as odoo_fields  # doc-pay
from odoo import models as odoo_models  # doc-pay
from odoo.addons.documents_hr.models.res_company import (  # doc-pay
    _ensure_group_edit_grant,
)

_PAYROLL_FOLDER_GROUPS = (
    "base.group_system,hr_payroll.group_hr_payroll_user"  # doc-pay
)


class PayrollDocsCompanyExtension(odoo_models.Model):  # doc-pay
    _inherit = "res.company"

    documents_hr_payroll_group_id = odoo_fields.Many2one(  # doc-pay
        "res.group.functional",
        string='Payroll Documents Default Group',  # doc-pay
        check_company=True,
        help='Functional group granted edit rights on the private employee Payroll folders.',
    )

    def _ensure_payroll_documents_groups(self):  # doc-pay
        """Create the functional payroll documents group for every company."""
        FuncGroup = self.env["res.group.functional"].sudo()  # doc-pay
        payroll_group = self.env.ref(  # doc-pay
            "hr_payroll.group_hr_payroll_user",  # doc-pay
            raise_if_not_found=False,
        )
        for company in self.sudo():
            if company.documents_hr_payroll_group_id:  # doc-pay
                continue
            label = f"Payroll Documents ({company.name})"  # doc-pay
            members = self.env["res.users"]  # doc-pay
            if payroll_group:
                members = (
                    self.env["res.users"]
                    .sudo()
                    .search(
                        [
                            ("share", "=", False),
                            ("company_ids", "in", [company.id]),  # doc-pay
                            (
                                "all_group_ids",
                                "in",
                                [payroll_group.id],
                            ),
                        ]
                    )
                )
            group = FuncGroup.search(
                [
                    ("name", "=", label),
                    ("company_id", "=", company.id),  # doc-pay
                ],
                limit=1,
            )
            if not group:
                group = FuncGroup.create(
                    {
                        "name": label,
                        "company_id": company.id,
                        "user_ids": [Command.set(members.ids)],  # doc-pay
                    }
                )
            company.write({"documents_hr_payroll_group_id": group.id})  # doc-pay

    def _grant_payroll_folder_edit_rights(self, employees):  # doc-pay
        self.ensure_one()
        payroll_group = self.documents_hr_payroll_group_id  # doc-pay
        if not payroll_group:
            return
        for employee in employees.sudo():  # doc-pay
            folder = employee.hr_employee_payroll_folder_id  # doc-pay
            if folder:
                _ensure_group_edit_grant(
                    self.env, folder, payroll_group  # doc-pay
                )


class PayrollDocsConfigExtension(odoo_models.TransientModel):  # doc-pay
    _inherit = "res.config.settings"  # doc-pay

    documents_hr_payroll_group_id = odoo_fields.Many2one(  # doc-pay
        related="company_id.documents_hr_payroll_group_id",  # doc-pay
        readonly=False,
        string='Payroll Documents Default Group',  # doc-pay
    )
