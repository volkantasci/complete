# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools

_OFFER_STATES = [
    ("open", "In Progress"),
    ("half_signed", "Partially Signed"),
    ("full_signed", "Fully Signed"),
    ("expired", "Expired"),
    ("refused", "Refused"),
    ("cancelled", "Cancelled"),
]


class HrContractRecruitmentReport(models.Model):
    _name = "hr.contract.recruitment.report"
    _description = "Salary Offer Analysis"
    _auto = False
    _order = "offer_create_date desc, id desc"

    offer_id = fields.Many2one(
        "hr.contract.salary.offer",
        string="Salary Offer",
        readonly=True,
    )
    applicant_id = fields.Many2one(
        "hr.applicant",
        string="Applicant",
        readonly=True,
    )
    job_id = fields.Many2one(
        "hr.job",
        string="Job",
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
    )
    offer_state = fields.Selection(
        selection=_OFFER_STATES,
        string="Offer Status",
        readonly=True,
    )
    offer_create_date = fields.Datetime(
        string="Offer Date",
        readonly=True,
    )
    in_progress = fields.Integer(string="In Progress", readonly=True)
    partially_signed = fields.Integer(string="Partially Signed", readonly=True)
    fully_signed = fields.Integer(string="Fully Signed", readonly=True)
    refused = fields.Integer(string="Refused", readonly=True)
    expired = fields.Integer(string="Expired", readonly=True)
    cancelled = fields.Integer(string="Cancelled", readonly=True)

    def _select(self):
        return """
            SELECT
                o.id AS id,
                o.id AS offer_id,
                o.applicant_id AS applicant_id,
                o.employee_job_id AS job_id,
                o.company_id AS company_id,
                o.state AS offer_state,
                o.offer_create_date AS offer_create_date,
                CASE WHEN o.state = 'open' THEN 1 ELSE 0 END AS in_progress,
                CASE WHEN o.state = 'half_signed' THEN 1 ELSE 0 END AS partially_signed,
                CASE WHEN o.state = 'full_signed' THEN 1 ELSE 0 END AS fully_signed,
                CASE WHEN o.state = 'refused' THEN 1 ELSE 0 END AS refused,
                CASE WHEN o.state = 'expired' THEN 1 ELSE 0 END AS expired,
                CASE WHEN o.state = 'cancelled' THEN 1 ELSE 0 END AS cancelled
        """

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                {self._select()}
                FROM hr_contract_salary_offer o
            )
            """
        )
