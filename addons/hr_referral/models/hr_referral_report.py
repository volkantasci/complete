# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.tools import SQL


class HrReferralReport(
    models.Model,
):
    _name = "hr.referral.report"
    _description = "Employee Referral Analysis"
    _auto = False
    _rec_name = "applicant_id"
    _order = "write_date desc, id desc"

    write_date = fields.Date(string="Date", readonly=True)
    earned_points = fields.Integer(
        string="Earned Points", readonly=True, aggregator="sum"
    )
    points_not_hired = fields.Integer(
        string="Points For Not Hired", readonly=True, aggregator="sum"
    )
    applicant_id = fields.Many2one("hr.applicant", string="Applicant", readonly=True)
    employee_referral_hired = fields.Integer(
        string="Hired", readonly=True, aggregator="sum"
    )
    employee_referral_refused = fields.Integer(
        string="Not Hired", readonly=True, aggregator="sum"
    )
    ref_user_id = fields.Many2one("res.users", string="Referrer", readonly=True)
    job_id = fields.Many2one("hr.job", string="Job Position", readonly=True)
    department_id = fields.Many2one("hr.department", string="Department", readonly=True)
    medium_id = fields.Many2one("utm.medium", string="Medium", readonly=True)
    referral_state = fields.Selection(
        selection=[
            ("progress", "In Progress"),
            ("hired", "Hired"),
            ("closed", "Not Hired"),
        ],
        string="Referral Status",
        readonly=True,
    )
    company_id = fields.Many2one("res.company", string="Company", readonly=True)

    def _query(self):
        return SQL(
            """
            WITH point_totals AS (
                SELECT applicant_id, SUM(points)::integer AS points
                  FROM hr_referral_points
                 WHERE applicant_id IS NOT NULL
              GROUP BY applicant_id
            )
            SELECT
                a.id AS id,
                a.write_date::date AS write_date,
                COALESCE(p.points, 0) AS earned_points,
                CASE
                    WHEN a.referral_state = 'closed'
                    THEN COALESCE(p.points, 0) ELSE 0
                END AS points_not_hired,
                a.id AS applicant_id,
                CASE WHEN a.referral_state = 'hired' THEN 1 ELSE 0 END
                    AS employee_referral_hired,
                CASE WHEN a.referral_state = 'closed' THEN 1 ELSE 0 END
                    AS employee_referral_refused,
                a.ref_user_id AS ref_user_id,
                a.job_id AS job_id,
                j.department_id AS department_id,
                a.medium_id AS medium_id,
                a.referral_state AS referral_state,
                a.company_id AS company_id
              FROM hr_applicant a
              LEFT JOIN hr_job j ON j.id = a.job_id
              LEFT JOIN point_totals p ON p.applicant_id = a.id
             WHERE a.ref_user_id IS NOT NULL
            """
        )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.execute_query(
            SQL(
                "CREATE VIEW %s AS %s",
                SQL.identifier(self._table),
                self._query(),
            )
        )
