# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.tools import SQL


class HrReferralRewardReport(
    models.Model,
):
    _name = "hr.referral.reward.report"
    _description = "Employee Referral Reward Analysis"
    _auto = False
    _rec_name = "reward_id"
    _order = "write_date desc, id desc"

    write_date = fields.Date(string="Date", readonly=True)
    cost = fields.Integer(string="Unit Cost", readonly=True, aggregator="sum")
    awarded_employee_id = fields.Many2one(
        "res.users", string="Awarded Employee", readonly=True
    )
    rewarded_employees = fields.Integer(
        string="Rewarded Employees", readonly=True, aggregator="sum"
    )
    reward_id = fields.Many2one("hr.referral.reward", string="Reward", readonly=True)
    company_id = fields.Many2one("res.company", string="Company", readonly=True)

    def _query(self):
        return SQL(
            """
            SELECT
                p.id AS id,
                p.write_date::date AS write_date,
                r.cost AS cost,
                p.ref_user_id AS awarded_employee_id,
                1 AS rewarded_employees,
                r.id AS reward_id,
                p.company_id AS company_id
              FROM hr_referral_points p
              JOIN hr_referral_reward r ON r.id = p.hr_referral_reward_id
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
