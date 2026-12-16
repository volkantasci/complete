# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

_EMPLOYEE_GROUPS = "hr.group_hr_user,hr_payroll.group_hr_payroll_user"


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    salary_offers_count = fields.Integer(
        string="Salary Offers Count",
        compute="_compute_salary_offers_count",
        groups=_EMPLOYEE_GROUPS,
    )
    contract_reviews_count = fields.Integer(
        string="Contract Reviews Count",
        compute="_compute_contract_reviews_count",
        groups=_EMPLOYEE_GROUPS,
    )

    @api.depends("id")
    def _compute_salary_offers_count(self):
        Offer = self.env["hr.contract.salary.offer"].sudo()
        for employee in self:
            employee.salary_offers_count = Offer.search_count(
                [("employee_id", "=", employee.id)]
            )

    @api.depends("id")
    def _compute_contract_reviews_count(self):
        Offer = self.env["hr.contract.salary.offer"].sudo()
        for employee in self:
            employee.contract_reviews_count = Offer.search_count(
                [
                    ("employee_id", "=", employee.id),
                    ("state", "in", ["half_signed", "full_signed"]),
                ]
            )

    def action_generate_offer(self):
        self.ensure_one()
        offer = self.env["hr.contract.salary.offer"].create(
            {
                "employee_id": self.id,
                "company_id": self.company_id.id or self.env.company.id,
                "employee_job_id": self.job_id.id,
                "department_id": self.department_id.id,
                "job_title": self.job_title or self.job_id.name,
                "resource_calendar_id": self.resource_calendar_id.id,
                "structure_type_id": self.structure_type_id.id,
                "salary_amount": self.wage,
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
            "domain": [("employee_id", "=", self.id)],
            "context": {"default_employee_id": self.id},
        }

    def action_show_contract_reviews(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Contract Reviews"),
            "res_model": "hr.contract.salary.offer",
            "view_mode": "kanban,list,form",
            "domain": [
                ("employee_id", "=", self.id),
                ("state", "in", ["half_signed", "full_signed"]),
            ],
        }


class HrEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    salary_offers_count = fields.Integer(
        string="Salary Offers Count",
        compute="_compute_public_salary_counts",
        compute_sudo=True,
    )
    contract_reviews_count = fields.Integer(
        string="Contract Reviews Count",
        compute="_compute_public_salary_counts",
        compute_sudo=True,
    )

    @api.depends_context("uid")
    def _compute_public_salary_counts(self):
        Offer = self.env["hr.contract.salary.offer"].sudo()
        for public in self:
            employee = public.sudo().employee_id
            if not employee:
                public.salary_offers_count = 0
                public.contract_reviews_count = 0
                continue
            offers = Offer.search([("employee_id", "=", employee.id)])
            public.salary_offers_count = len(offers)
            public.contract_reviews_count = len(
                offers.filtered(lambda o: o.state in ("half_signed", "full_signed"))
            )

    def action_show_offers(self):
        self.ensure_one()
        return self.sudo().employee_id.action_show_offers()

    def action_show_contract_reviews(self):
        self.ensure_one()
        return self.sudo().employee_id.action_show_contract_reviews()
