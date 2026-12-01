# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.tools import SQL

from .helpdesk_ticket_analysis import TICKET_PRIORITIES


class HelpdeskSLAReportAnalysis(models.Model):
    _name = "helpdesk.sla.report.analysis"
    _description = "SLA Status Analysis"
    _auto = False
    _order = "create_date DESC"

    ticket_id = fields.Many2one(comodel_name="helpdesk.ticket", string="Ticket", readonly=True)
    create_date = fields.Datetime(string="Ticket Create Date", readonly=True)
    priority = fields.Selection(
        selection=TICKET_PRIORITIES, string="Minimum Priority", readonly=True
    )
    user_id = fields.Many2one(comodel_name="res.users", string="Assigned To", readonly=True)
    partner_id = fields.Many2one(comodel_name="res.partner", string="Customer", readonly=True)
    stage_id = fields.Many2one(comodel_name="helpdesk.stage", string="Stage", readonly=True)
    ticket_closed = fields.Boolean(string="Ticket Closed", readonly=True)
    ticket_close_hours = fields.Float(
        string="Working Hours to Close",
        aggregator="avg",
        readonly=True,
    )
    ticket_open_hours = fields.Float(
        string="Hours Open",
        aggregator="avg",
        readonly=True,
    )
    ticket_assignation_hours = fields.Float(
        string="Working Hours to Assign",
        aggregator="avg",
        readonly=True,
    )
    close_date = fields.Datetime(string="Close date", readonly=True)
    assign_date = fields.Datetime(string="First assignment date", readonly=True)
    rating_last_value = fields.Float(
        string="Rating (/5)",
        aggregator="avg",
        readonly=True,
    )
    rating_avg = fields.Float(
        string="Average Rating",
        aggregator="avg",
        readonly=True,
    )
    team_id = fields.Many2one(comodel_name="helpdesk.team", string="Helpdesk Team", readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", string="Company", readonly=True)
    tag_ids = fields.Many2many(
        comodel_name="helpdesk.tag",
        relation="helpdesk_tag_helpdesk_ticket_rel",
        column1="helpdesk_ticket_id",
        column2="helpdesk_tag_id",
        string="Tags",
        readonly=True,
    )
    sla_id = fields.Many2one(comodel_name="helpdesk.sla", string="SLA", readonly=True)
    sla_stage_id = fields.Many2one(comodel_name="helpdesk.stage", string="SLA Stage", readonly=True)
    sla_deadline = fields.Datetime(string="SLA Deadline", readonly=True)
    sla_status = fields.Selection(
        selection=[
            ("failed", "SLA Failed"),
            ("reached", "SLA Success"),
            ("ongoing", "SLA in Progress"),
        ],
        string="Status",
        readonly=True,
    )
    sla_fail = fields.Boolean(string="SLA Failed", readonly=True)
    sla_success = fields.Boolean(string="SLA Reached", readonly=True)
    sla_exceeded_hours = fields.Float(
        string="Working Hours to Reach SLA",
        aggregator="avg",
        readonly=True,
    )
    sla_status_failed = fields.Integer(string="Number of SLA Failed", readonly=True)

    def _select(self):
        return SQL(
            """
            SELECT
                ST.id AS id,
                T.id AS ticket_id,
                T.create_date AS create_date,
                T.priority AS priority,
                T.user_id AS user_id,
                T.partner_id AS partner_id,
                T.stage_id AS stage_id,
                COALESCE(STG.fold, FALSE) AS ticket_closed,
                NULLIF(T.close_hours, 0) AS ticket_close_hours,
                CASE
                    WHEN T.close_date IS NOT NULL THEN T.close_hours
                    ELSE EXTRACT(EPOCH FROM ((NOW() AT TIME ZONE 'UTC') - T.create_date)) / 3600.0
                END AS ticket_open_hours,
                NULLIF(T.assign_hours, 0) AS ticket_assignation_hours,
                T.close_date AS close_date,
                T.assign_date AS assign_date,
                NULLIF(T.rating_last_value, 0) AS rating_last_value,
                AVG(RT.rating) AS rating_avg,
                T.team_id AS team_id,
                T.company_id AS company_id,
                ST.sla_id AS sla_id,
                ST.sla_stage_id AS sla_stage_id,
                ST.deadline AS sla_deadline,
                ST.exceeded_hours AS sla_exceeded_hours,
                CASE
                    WHEN ST.reached_datetime IS NOT NULL THEN
                        CASE
                            WHEN ST.deadline IS NOT NULL
                                AND ST.reached_datetime > ST.deadline
                            THEN 'failed'
                            ELSE 'reached'
                        END
                    WHEN ST.deadline IS NOT NULL
                        AND ST.deadline < (NOW() AT TIME ZONE 'UTC')
                    THEN 'failed'
                    ELSE 'ongoing'
                END AS sla_status,
                CASE
                    WHEN (
                        ST.reached_datetime IS NOT NULL
                        AND ST.deadline IS NOT NULL
                        AND ST.reached_datetime > ST.deadline
                    ) OR (
                        ST.reached_datetime IS NULL
                        AND ST.deadline IS NOT NULL
                        AND ST.deadline < (NOW() AT TIME ZONE 'UTC')
                    )
                    THEN TRUE
                    ELSE FALSE
                END AS sla_fail,
                CASE
                    WHEN ST.reached_datetime IS NOT NULL
                        AND (ST.deadline IS NULL OR ST.reached_datetime <= ST.deadline)
                    THEN TRUE
                    ELSE FALSE
                END AS sla_success,
                CASE
                    WHEN (
                        ST.reached_datetime IS NOT NULL
                        AND ST.deadline IS NOT NULL
                        AND ST.reached_datetime > ST.deadline
                    ) OR (
                        ST.reached_datetime IS NULL
                        AND ST.deadline IS NOT NULL
                        AND ST.deadline < (NOW() AT TIME ZONE 'UTC')
                    )
                    THEN 1
                    ELSE 0
                END AS sla_status_failed
            """
        )

    def _from(self):
        return SQL(
            """
            FROM helpdesk_ticket T
            RIGHT JOIN helpdesk_sla_status ST ON ST.ticket_id = T.id
            LEFT JOIN helpdesk_sla SLA ON SLA.id = ST.sla_id
            LEFT JOIN helpdesk_stage STG ON STG.id = T.stage_id
            LEFT JOIN rating_rating RT
                ON RT.res_id = T.id
                AND RT.res_model = 'helpdesk.ticket'
                AND RT.consumed = TRUE
                AND RT.rating >= 1
            WHERE T.active = TRUE
            """
        )

    def _group_by(self):
        return SQL(
            """
            GROUP BY
                ST.id,
                T.id,
                STG.fold
            """
        )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            SQL(
                "CREATE OR REPLACE VIEW %s AS (%s %s %s)",
                SQL.identifier(self._table),
                self._select(),
                self._from(),
                self._group_by(),
            )
        )
