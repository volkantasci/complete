# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import (
    api as odoo_api,
)
from odoo import (
    fields as odoo_fields,
)
from odoo import (
    models as odoo_models,
)

_PAYROLL_GROUPS = "hr_payroll.group_hr_payroll_user"


class OfferApplicantBridge(odoo_models.Model):
    _inherit = "hr.applicant"

    salary_offer_ids = odoo_fields.One2many(
        "hr.contract.salary.offer",
        "applicant_id",
        string='Salary Offers',
    )
    salary_offers_count = odoo_fields.Integer(
        string='Salary Offers Count',
        compute="_compute_salary_offers_count",
    )
    proposed_contracts = odoo_fields.One2many(
        "hr.version",
        "applicant_id",
        string='Proposed Contracts',
    )
    proposed_contracts_count = odoo_fields.Integer(
        string='Proposed Contracts Count',
        compute="_compute_proposed_contracts_count",
    )

    @odoo_api.depends("salary_offer_ids")
    def _compute_salary_offers_count(self):
        for applicant in self:
            applicant.salary_offers_count = len(
                applicant.salary_offer_ids
            )

    @odoo_api.depends("proposed_contracts")
    def _compute_proposed_contracts_count(self):
        for applicant in self:
            applicant.proposed_contracts_count = len(
                applicant.proposed_contracts
            )

    def action_generate_offer(self):
        self.ensure_one()
        offer = self.env["hr.contract.salary.offer"].create(
            {
                "applicant_id": self.id,
                "company_id": self.company_id.id
                or self.env.company.id,
                "employee_job_id": self.job_id.id,
                "department_id": self.department_id.id,
                "job_title": self.job_id.name,
                "contract_start_date": odoo_fields.Date.today(),
            }
        )
        return offer._get_offer_form_action()

    def _get_contract_template(self):
        """Contract template for an applicant, read with elevated access.

        Contract templates (hr.version records without employee) are
        restricted to HR officers; recruiters still need the template values
        to compute an applicant offer. The result is returned with the
        caller's normal access.
        """
        self.ensure_one()
        job = self.job_id
        template = (
            job.sudo().contract_template_id
            if job and job._fields.get("contract_template_id")
            else self.env["hr.version"]
        )
        if not template:
            template = (
                self.env["hr.version"]
                .sudo()
                .search(
                    [
                        ("employee_id", "=", False),
                        ("active", "=", True),
                    ]
                    + (
                        [("company_id", "=", self.company_id.id)]
                        if self.company_id
                        else []
                    ),
                    order="id",
                    limit=1,
                )
            )
        return template.sudo(False)

    def action_show_offers(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Salary Offers'),
            "res_model": "hr.contract.salary.offer",
            "view_mode": "kanban,list,form",
            "domain": [("applicant_id", "=", self.id)],
            "context": {"default_applicant_id": self.id},
        }

    def action_show_proposed_contracts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._('Proposed Contracts'),
            "res_model": "hr.version",
            "view_mode": "list,form",
            "domain": [("applicant_id", "=", self.id)],
            "context": {"default_applicant_id": self.id},
        }
