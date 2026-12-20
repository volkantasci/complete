# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class EsgEmployeeReport(models.Model,):
    _name = "esg.employee.report"
    _description = "ESG HR Workforce Analysis"
    _auto = False
    _order = "id"

    count = fields.Integer(string="Count", readonly=True)
    sex = fields.Selection(
        selection=[("male", "Male"), ("female", "Female")],
        string="Sex",
        readonly=True,
        groups="hr.group_hr_user",
    )
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    department_id = fields.Many2one("hr.department", string="Department", readonly=True)
    is_team_leader = fields.Boolean(
        string="Team Leader", readonly=True, groups="hr.group_hr_user"
    )
    is_full_time = fields.Boolean(string="Full Time", readonly=True, groups="hr.group_hr_user")
    leadership_level = fields.Integer(
        string="Leadership Level", readonly=True, groups="hr.group_hr_user"
    )
    country_id = fields.Many2one("res.country", string="Country", readonly=True)
    wage = fields.Float(
        string="Wage",
        aggregator="avg",
        readonly=True,
        groups="hr.group_hr_manager",
    )
    job_id = fields.Many2one(
        "hr.job", string="Job Position", readonly=True, groups="hr.group_hr_user"
    )
    employee_type_id = fields.Many2one("hr.employee.type",
        string="Employee Type",
        readonly=True,
        groups="hr.group_hr_manager",
    )

    def init(self):
        self.env.registry.post_init(self._create_employee_report_view, self.env.cr)

    def _leadership_level_subquery(self,):
        return """
            WITH RECURSIVE leadership AS (
                SELECT e.id AS employee_id, 0 AS level, ARRAY[e.id] AS visited
                FROM hr_employee e
                WHERE NOT EXISTS (
                    SELECT 1 FROM hr_employee child WHERE child.parent_id = e.id
                )
                UNION ALL
                SELECT parent.id AS employee_id,
                       leadership.level + 1 AS level,
                       leadership.visited || parent.id AS visited
                FROM leadership
                JOIN hr_employee child ON child.id = leadership.employee_id
                JOIN hr_employee parent ON parent.id = child.parent_id
                WHERE parent.id IS NOT NULL
                  AND NOT (parent.id = ANY(leadership.visited))
                  AND leadership.level < 100
            ),
            leadership_levels AS (
                SELECT employee_id, MAX(level) AS level
                FROM leadership
                GROUP BY employee_id
            )
        """

    def _select(self):
        return """
            e.id AS id,
            1 AS count,
            v.sex AS sex,
            e.company_id AS company_id,
            v.department_id AS department_id,
            CASE WHEN EXISTS (
                SELECT 1 FROM hr_employee subordinate WHERE subordinate.parent_id = e.id
            ) THEN TRUE ELSE FALSE END AS is_team_leader,
            CASE WHEN rc.id IS NOT NULL AND rc.full_time_required_hours > 0
                THEN ABS(rc.hours_per_week - rc.full_time_required_hours) < 0.0005
                WHEN rc.id IS NOT NULL
                THEN COALESCE(rc.hours_per_week, 0) > 0
                ELSE FALSE END AS is_full_time,
            COALESCE(levels.level, 0) AS leadership_level,
            v.country_id AS country_id,
            CASE WHEN rc.hours_per_week IS NOT NULL AND rc.hours_per_week <> 0
                THEN v.wage * 12.0 / 52.0 / rc.hours_per_week
                ELSE v.wage END AS wage,
            v.job_id AS job_id,
            v.employee_type_id AS employee_type_id
        """

    def _from(self):
        return """
            FROM hr_employee e
            JOIN hr_version v ON v.id = e.current_version_id
            LEFT JOIN resource_calendar rc ON rc.id = v.resource_calendar_id
            LEFT JOIN leadership_levels levels ON levels.employee_id = e.id
        """

    def _where(self):
        return "WHERE e.active IS TRUE"

    def _group_by(self):
        return ""

    def _create_employee_report_view(self, cr):
        query = (
            f"CREATE OR REPLACE VIEW esg_employee_report AS "
            f"{self._leadership_level_subquery()} "
            f"SELECT {self._select()} "
            f"{self._from()} "
            f"{self._where()} "
            f"{self._group_by()}"
        )
        cr.execute(query)

    @api.model
    def get_overall_pay_gap(self,):
        hr_officer_group = "hr.group_hr_user"
        if not self.env.user.has_group(hr_officer_group):
            return {}
        self.env.flush_all()
        company_ids = self.env.companies.ids or [self.env.company.id]
        self.env.cr.execute(
            """
            SELECT
                percentile_cont(0.5) WITHIN GROUP (ORDER BY wage)
                    FILTER (WHERE sex = 'male') AS male_median,
                percentile_cont(0.5) WITHIN GROUP (ORDER BY wage)
                    FILTER (WHERE sex = 'female') AS female_median
            FROM esg_employee_report
            WHERE company_id = ANY(%s) AND wage IS NOT NULL
            """,
            (company_ids,),
        )
        row = self.env.cr.fetchone()
        male_median = row[0] if row else None
        female_median = row[1] if row else None
        if male_median in (None, 0) or female_median in (None, 0):
            return False
        return round((male_median - female_median) / male_median * 100.0, 2)
