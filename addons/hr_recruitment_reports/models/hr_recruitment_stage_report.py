# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.tools import SQL


class HrRecruitmentStageReport(
    models.Model):
    _name = "hr.recruitment.stage.report"
    _description = "Recruitment Hiring Velocity"
    _auto = False

    applicant_id = fields.Many2one(
        "hr.applicant", string="Applicant", readonly=True
    )
    name = fields.Char(string="Applicant Name", readonly=True)
    stage_id = fields.Many2one(
        "hr.recruitment.stage", string="Stage", readonly=True
    )
    job_id = fields.Many2one("hr.job", string="Job Position", readonly=True)
    days_in_stage = fields.Float(
        string="Days in Stage", readonly=True, aggregator="avg"
    )
    state = fields.Selection(
        selection=[
            ("is_hired", "Hired"),
            ("in_progress", "In Progress"),
            ("refused", "Refused"),
            ("archived", "Archived"),
        ],
        string="Status",
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", readonly=True
    )
    date_begin = fields.Date(string="Start Date", readonly=True)
    date_end = fields.Date(string="End Date", readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.execute_query(
            SQL(
                """
                CREATE VIEW %s AS
                WITH expanded AS (
                    SELECT
                        a.id AS applicant_id,
                        a.partner_name AS name,
                        a.job_id AS job_id,
                        a.company_id AS company_id,
                        a.active AS active,
                        a.refuse_reason_id AS refuse_reason_id,
                        a.refuse_date AS refuse_date,
                        a.date_closed AS date_closed,
                        a.create_date AS create_date,
                        s.id AS stage_id,
                        s.sequence AS stage_sequence,
                        s.hired_stage AS hired_stage,
                        COALESCE(step.duration, '0')::double precision
                            AS duration_minutes
                      FROM hr_applicant a
                      CROSS JOIN LATERAL jsonb_each_text(
                          (a.duration_tracking - 'd' - 's'
                          ) || jsonb_build_object(
                              a.duration_tracking->>'s',
                              COALESCE(
                                  (
                                      a.duration_tracking
                                      ->> (a.duration_tracking->>'s')
                                  )::double precision,
                                  0
                              )
                              + GREATEST(
                                  EXTRACT(
                                      EPOCH FROM (
                                          timezone('UTC', now())
                                          - (a.duration_tracking->>'d')::timestamp
                                      )
                                  ) / 60.0,
                                  0
                              )
                          )
                      ) AS step(stage_key, duration)
                      JOIN hr_recruitment_stage s
                        ON s.id = step.stage_key::integer
                       AND s.hired_stage IS NOT TRUE
                     WHERE a.job_id IS NOT NULL
                       AND a.duration_tracking IS NOT NULL
                       AND NULLIF(a.duration_tracking->>'s', '') IS NOT NULL
                ),
                cumulated AS (
                    SELECT
                        e.*,
                        SUM(e.duration_minutes) OVER (
                            PARTITION BY e.applicant_id
                            ORDER BY e.stage_sequence, e.stage_id
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                        ) AS cumulative_minutes
                      FROM expanded e
                ),
                timed AS (
                    SELECT
                        c.*,
                        COALESCE(
                            LAG(c.cumulative_minutes) OVER (
                                PARTITION BY c.applicant_id
                                ORDER BY c.stage_sequence, c.stage_id
                            ),
                            0
                        ) AS previous_minutes
                      FROM cumulated c
                )
                SELECT
                    ROW_NUMBER() OVER (
                        ORDER BY t.date_begin_ts, t.applicant_id,
                                 t.stage_sequence, t.stage_id
                    ) AS id,
                    t.applicant_id,
                    t.name,
                    t.stage_id,
                    t.job_id,
                    CASE
                        WHEN t.refuse_date IS NOT NULL THEN
                            ABS(
                                EXTRACT(
                                    DAY FROM t.date_end_ts
                                    - COALESCE(t.refuse_date, t.create_date)
                                )
                            )
                        ELSE
                            EXTRACT(DAY FROM t.date_end_ts - t.date_begin_ts)
                    END::double precision AS days_in_stage,
                    CASE
                        WHEN t.active IS FALSE
                         AND t.refuse_reason_id IS NOT NULL THEN 'refused'
                        WHEN t.active IS FALSE THEN 'archived'
                        WHEN t.date_closed IS NOT NULL THEN 'is_hired'
                        ELSE 'in_progress'
                    END AS state,
                    t.company_id,
                    t.date_begin_ts::date AS date_begin,
                    t.date_end_ts::date AS date_end
                  FROM (
                      SELECT
                          td.*,
                          td.create_date
                              + (td.previous_minutes * INTERVAL '1 minute')
                              AS date_begin_ts,
                          CASE
                              WHEN td.hired_stage IS TRUE THEN td.date_closed
                              ELSE td.create_date
                                   + (
                                       td.cumulative_minutes
                                       * INTERVAL '1 minute'
                                   )
                          END AS date_end_ts
                        FROM timed td
                  ) t
                """,
                SQL.identifier(self._table),
            )
        )
