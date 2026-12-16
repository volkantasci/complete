# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from dateutil.relativedelta import relativedelta
from odoo import fields, models

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"


class HrVersion(models.Model):
    _inherit = "hr.version"

    origin_version_id = fields.Many2one(
        "hr.version",
        string="Origin Version",
        index=True,
        ondelete="set null",
    )
    hash_token = fields.Char(string="Hash Token", copy=False, index=True)
    applicant_id = fields.Many2one(
        "hr.applicant",
        string="Applicant",
        index=True,
        ondelete="set null",
        groups=_PAYROLL_GROUPS,
    )
    sign_template_id = fields.Many2one(
        "sign.template",
        string="Sign Template",
    )
    sign_template_signatories_ids = fields.One2many(
        "hr.contract.signatory",
        "contract_template_id",
        string="Signatories",
    )
    contract_update_template_id = fields.Many2one(
        "sign.template",
        string="Contract Update Sign Template",
    )
    contract_update_signatories_ids = fields.One2many(
        "hr.contract.signatory",
        "update_contract_template_id",
        string="Update Signatories",
    )
    salary_offer_ids = fields.One2many(
        "hr.contract.salary.offer",
        "employee_version_id",
        string="Salary Offers",
    )
    originated_offer_id = fields.Many2one(
        "hr.contract.salary.offer",
        string="Originated Salary Offer",
        index=True,
        ondelete="set null",
    )

    def _generate_salary_simulation_payslip(self, date_from=None, date_to=None):
        self.ensure_one()
        employee = self.employee_id
        if not employee:
            return self.env["hr.payslip"]
        date_from = fields.Date.to_date(
            date_from or self.contract_date_start
        ) or fields.Date.context_today(self)
        date_to = fields.Date.to_date(date_to) or (date_from + relativedelta(months=1, days=-1))
        values = {
            "employee_id": employee.id,
            "date_from": date_from,
            "date_to": date_to,
            "version_id": self.id,
        }
        if self._fields.get("structure_id") and self.structure_id:
            values["struct_id"] = self.structure_id.id
        try:
            slip = self.env["hr.payslip"].new(values)
            slip.compute_sheet()
            return slip
        except Exception:
            return self.env["hr.payslip"]
