# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import fields, models, tools


class HrAppraisalSkillEvolutionReport(models.Model):
    _name = "hr.appraisal.skill.evolution.report"
    _description = "Appraisal Skills Evolution Report"
    _auto = False
    _order = "date desc, skill_type_id asc, skill_id asc, employee_id asc"

    date = fields.Date("Date", readonly=True, index=False)
    employee_id = fields.Many2one(comodel_name="hr.employee", string="Employee", readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", string="Company", readonly=True)
    department_id = fields.Many2one(
        comodel_name="hr.department", string="Department", readonly=True
    )
    skill_type_id = fields.Many2one(
        comodel_name="hr.skill.type", string="Skill Type", readonly=True
    )
    skill_id = fields.Many2one(comodel_name="hr.skill", string="Skill", readonly=True)
    level_progress_average = fields.Float(
        string="Average Progress (%)",
        readonly=True,
        aggregator="avg",
        digits=(16, 1),
    )
    level_progress_count = fields.Integer(
        string="Total Assessed",
        readonly=True,
        aggregator="sum",
    )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        view_ddl = f"CREATE VIEW {self._table} AS ("
        self.env.cr.execute(
            view_ddl
            + """
                WITH timeline AS (
                    SELECT DISTINCT valid_from AS snap_date
                    FROM hr_employee_skill
                    WHERE valid_from IS NOT NULL
                    UNION
                    SELECT DISTINCT valid_to AS snap_date
                    FROM hr_employee_skill
                    WHERE valid_to IS NOT NULL
                ),
                emp_skills AS (
                    SELECT DISTINCT employee_id, skill_id
                    FROM hr_employee_skill
                )
                SELECT
                    ROW_NUMBER() OVER (
                        ORDER BY t.snap_date, latest.skill_type_id, es.skill_id, e.id
                    ) AS id,
                    t.snap_date AS date,
                    e.id AS employee_id,
                    e.company_id AS company_id,
                    v.department_id AS department_id,
                    latest.skill_type_id AS skill_type_id,
                    es.skill_id AS skill_id,
                    COALESCE(lvl.level_progress, 0)::double precision AS level_progress_average,
                    1 AS level_progress_count
                FROM timeline t
                CROSS JOIN emp_skills es
                JOIN hr_employee e
                    ON e.id = es.employee_id AND e.active IS TRUE
                LEFT JOIN hr_version v
                    ON v.id = e.current_version_id
                JOIN LATERAL (
                    SELECT s.skill_type_id, s.skill_level_id
                    FROM hr_employee_skill s
                    WHERE s.employee_id = es.employee_id
                      AND s.skill_id = es.skill_id
                      AND (s.valid_from IS NULL OR s.valid_from <= t.snap_date)
                      AND (s.valid_to IS NULL OR s.valid_to >= t.snap_date)
                    ORDER BY s.valid_from DESC NULLS LAST, s.id DESC
                    LIMIT 1
                ) latest ON TRUE
                LEFT JOIN hr_skill_level lvl
                    ON lvl.id = latest.skill_level_id
            )
            """
        )
