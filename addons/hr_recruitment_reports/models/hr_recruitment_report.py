# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.tools import SQL

_EMPTY_SQL = SQL()


class HrRecruitmentReport(models.Model):
    _name = "hr.recruitment.report"
    _description = "Recruitment Application Analysis"
    _auto = False
    _rec_name = "create_date"
    _order = "create_date desc"

    count = fields.Integer(string="Applications", readonly=True, aggregator="sum")
    refused = fields.Integer(string="Refused", readonly=True, aggregator="sum")
    hired = fields.Integer(string="Hired", readonly=True, aggregator="sum")
    hiring_ratio = fields.Integer(
        string="Hiring Ratio", readonly=True, aggregator="avg"
    )
    meetings_amount = fields.Integer(
        string="Meetings", readonly=True, aggregator="sum"
    )
    in_progress = fields.Integer(
        string="In Progress", readonly=True, aggregator="sum"
    )
    state = fields.Selection(
        selection=[
            ("in_progress", "In Progress"),
            ("is_hired", "Hired"),
            ("refused", "Refused"),
        ],
        string="Status",
        readonly=True,
    )
    recruiter_id = fields.Many2one(
        "hr.employee", string="Recruiter", readonly=True
    )
    create_date = fields.Date(string="Application Date", readonly=True)
    create_uid = fields.Many2one(
        "res.users", string="Created by", readonly=True
    )
    date_closed = fields.Date(string="Hire Date", readonly=True)
    stage_id = fields.Many2one(
        "hr.recruitment.stage", string="Stage", readonly=True
    )
    name = fields.Char(string="Applicant", readonly=True)
    job_id = fields.Many2one("hr.job", string="Job Position", readonly=True)
    medium_id = fields.Many2one("utm.medium", string="Medium", readonly=True)
    source_id = fields.Many2one("utm.source", string="Source", readonly=True)
    process_duration = fields.Integer(
        string="Process Duration", readonly=True, aggregator="avg"
    )
    refuse_reason_id = fields.Many2one(
        "hr.applicant.refuse.reason", string="Refuse Reason", readonly=True
    )
    company_id = fields.Many2one(
        "res.company", string="Company", readonly=True
    )

    def _query(self, fields=_EMPTY_SQL, from_clause=_EMPTY_SQL):
        """Return the SQL query that backs this reporting view.

        Dependent modules may pass extra select expressions through "fields"
        (with or without a leading comma) and extra joins or SQL fragments
        through "from_clause". Both fragments are placed inside the same
        grouped query so additional applicant-based metrics compose cleanly.
        """
        base_fields = SQL("""
            a.id AS id,
            a.partner_name AS name,
            a.create_date::date AS create_date,
            a.create_uid AS create_uid,
            a.date_closed::date AS date_closed,
            a.stage_id AS stage_id,
            a.job_id AS job_id,
            a.medium_id AS medium_id,
            a.source_id AS source_id,
            a.refuse_reason_id AS refuse_reason_id,
            a.company_id AS company_id,
            a.recruiter_id AS recruiter_id,
            CASE
                WHEN a.refuse_reason_id IS NOT NULL OR a.active IS TRUE
                THEN 1 ELSE 0
            END AS count,
            CASE
                WHEN a.refuse_reason_id IS NOT NULL THEN 1 ELSE 0
            END AS refused,
            CASE
                WHEN a.refuse_reason_id IS NULL
                 AND a.active IS TRUE
                 AND a.date_closed IS NOT NULL
                THEN 1 ELSE 0
            END AS hired,
            CASE WHEN a.date_closed IS NOT NULL THEN 100 ELSE 0 END
                AS hiring_ratio,
            CASE
                WHEN a.active IS NOT FALSE AND a.date_closed IS NULL
                THEN 1 ELSE 0
            END AS in_progress,
            CASE
                WHEN a.active IS FALSE THEN 'refused'
                WHEN a.date_closed IS NOT NULL THEN 'is_hired'
                ELSE 'in_progress'
            END AS state,
            CASE
                WHEN a.date_closed IS NOT NULL
                THEN date_part('day', a.date_closed - a.create_date)::integer
                ELSE NULL
            END AS process_duration,
            COUNT(m.id) AS meetings_amount
        """)
        if fields:
            leading_code = fields._sql_tuple[0].lstrip()
            if leading_code.startswith(","):
                base_fields = SQL("%s%s", base_fields, fields)
            else:
                base_fields = SQL("%s, %s", base_fields, fields)
        return SQL(
            """
            SELECT %s
              FROM hr_applicant a
              LEFT JOIN calendar_event m ON m.applicant_id = a.id
              %s
             WHERE a.job_id IS NOT NULL
          GROUP BY a.id
            """,
            base_fields,
            from_clause,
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

    def action_open_applicant(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name or self.env._("Applicant"),
            "res_model": "hr.applicant",
            "res_id": self.id,
            "view_mode": "form",
            "target": "current",
        }

    def get_leaderboard(self):
        """Return the top three recruiters for each ranking criterion.

        Every section is keyed by its display label and contains a list of up
        to three ranked entries with the employee id, name, and metric value.
        Results are restricted to the active allowed companies.
        """
        company_ids = (
            self.env.context.get("allowed_company_ids") or self.env.companies.ids
        )
        groups = self._read_group(
            [
                ("company_id", "in", list(company_ids) + [False]),
                ("recruiter_id", "!=", False),
            ],
            ["recruiter_id"],
            [
                "count:sum",
                "meetings_amount:sum",
                "hired:sum",
                "hiring_ratio:avg",
            ],
        )
        criteria = [
            (self.env._("Total applicants"), 1, True),
            (self.env._("Total Meetings"), 2, True),
            (self.env._("Total Hired"), 3, True),
            (self.env._("Hiring ratio"), 4, False),
        ]
        leaderboard = {}
        for label, value_index, as_integer in criteria:
            ranked = []
            rows = sorted(
                groups,
                key=lambda row: (
                    row[value_index] or 0.0,
                    row[0].id if row[0] else 0,
                ),
                reverse=True,
            )
            for rank, row in enumerate(rows[:3], start=1):
                recruiter = row[0]
                raw_value = row[value_index] or 0
                value = (
                    int(raw_value)
                    if as_integer
                    else round(float(raw_value), 2)
                )
                ranked.append(
                    {
                        "rank": rank,
                        "id": recruiter.id,
                        "recruiter_id": recruiter.id,
                        "name": recruiter.name,
                        "recruiter_name": recruiter.name,
                        "value": value,
                    }
                )
            leaderboard[label] = ranked
        return leaderboard
