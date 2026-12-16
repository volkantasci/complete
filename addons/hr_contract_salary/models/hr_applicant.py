# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"


class HrApplicant(models.Model):
    _inherit = "hr.applicant"

    salary_offer_ids = fields.One2many(
        "hr.contract.salary.offer",
        "applicant_id",
        string="Salary Offers",
    )
    salary_offers_count = fields.Integer(
        string="Salary Offers Count",
        compute="_compute_salary_offers_count",
    )
    proposed_contracts = fields.One2many(
        "hr.version",
        "applicant_id",
        string="Proposed Contracts",
    )
    proposed_contracts_count = fields.Integer(
        string="Proposed Contracts Count",
        compute="_compute_proposed_contracts_count",
    )

    @api.depends("salary_offer_ids")
    def _compute_salary_offers_count(self):
        for applicant in self:
            applicant.salary_offers_count = len(applicant.salary_offer_ids)

    @api.depends("proposed_contracts")
    def _compute_proposed_contracts_count(self):
        for applicant in self:
            applicant.proposed_contracts_count = len(applicant.proposed_contracts)

    def action_generate_offer(self):
        self.ensure_one()
        offer = self.env["hr.contract.salary.offer"].create(
            {
                "applicant_id": self.id,
                "company_id": self.company_id.id or self.env.company.id,
                "employee_job_id": self.job_id.id,
                "department_id": self.department_id.id,
                "job_title": self.job_id.name,
                "contract_start_date": fields.Date.today(),
            }
        )
        return offer._get_offer_form_action()

    def action_show_offers(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Salary Offers"),
            "res_model": "hr.contract.salary.offer",
            "view_mode": "kanban,list,form",
            "domain": [("applicant_id", "=", self.id)],
            "context": {"default_applicant_id": self.id},
        }

    def action_show_proposed_contracts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Proposed Contracts"),
            "res_model": "hr.version",
            "view_mode": "list,form",
            "domain": [("applicant_id", "=", self.id)],
            "context": {"default_applicant_id": self.id},
        }
