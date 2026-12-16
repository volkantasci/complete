# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import fields as odoo_fields
from odoo import models as odoo_models
from odoo.addons.documents_hr.models.res_company import (
    _ensure_group_edit_grant,
)

_PAYROLL_FOLDER_GROUPS = (
    "base.group_system,hr_payroll.group_hr_payroll_user"
)


class PayrollDocsCompanyExtension(odoo_models.Model):
    _inherit = "res.company"

    documents_hr_payroll_group_id = odoo_fields.Many2one(
        "res.group.functional",
        string='Payroll Documents Default Group',
        check_company=True,
        help='Functional group granted edit rights on the private employee Payroll folders.',
    )

    def _ensure_payroll_documents_groups(self):
        """Create the functional payroll documents group for every company."""
        FuncGroup = self.env["res.group.functional"].sudo()
        payroll_group = self.env.ref(
            "hr_payroll.group_hr_payroll_user",
            raise_if_not_found=False,
        )
        for company in self.sudo():
            if company.documents_hr_payroll_group_id:
                continue
            label = f"Payroll Documents ({company.name})"
            members = self.env["res.users"]
            if payroll_group:
                members = (
                    self.env["res.users"]
                    .sudo()
                    .search(
                        [
                            ("share", "=", False),
                            ("company_ids", "in", [company.id]),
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
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if not group:
                group = FuncGroup.create(
                    {
                        "name": label,
                        "company_id": company.id,
                        "user_ids": [Command.set(members.ids)],
                    }
                )
            company.write({"documents_hr_payroll_group_id": group.id})

    def _grant_payroll_folder_edit_rights(self, employees):
        self.ensure_one()
        payroll_group = self.documents_hr_payroll_group_id
        if not payroll_group:
            return
        for employee in employees.sudo():
            folder = employee.hr_employee_payroll_folder_id
            if folder:
                _ensure_group_edit_grant(
                    self.env, folder, payroll_group
                )


class PayrollDocsConfigExtension(odoo_models.TransientModel):
    _inherit = "res.config.settings"

    documents_hr_payroll_group_id = odoo_fields.Many2one(
        related="company_id.documents_hr_payroll_group_id",
        readonly=False,
        string='Payroll Documents Default Group',
    )
