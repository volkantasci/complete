# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.tools import SQL

TICKET_PRIORITIES = [
    ("0", "Low priority"),
    ("1", "Medium priority"),
    ("2", "High priority"),
    ("3", "Urgent"),
]


class HelpdeskTicketReportAnalysis(models.Model):
    _name = "helpdesk.ticket.report.analysis"
    _description = "Ticket Analysis"
    _auto = False
    _order = "create_date DESC"

    ticket_id = fields.Many2one(comodel_name="helpdesk.ticket", string="Ticket", readonly=True)
    description = fields.Text(string="Description", readonly=True)
    tag_ids = fields.Many2many(
        comodel_name="helpdesk.tag",
        relation="helpdesk_tag_helpdesk_ticket_rel",
        column1="helpdesk_ticket_id",
        column2="helpdesk_tag_id",
        string="Tags",
        readonly=True,
    )
    ticket_ref = fields.Char(string="Ticket IDs Sequence", readonly=True)
    name = fields.Char(string="Subject", readonly=True)
    sla_fail = fields.Boolean(string="Failed SLA Ticket", readonly=True)
    sla_success = fields.Boolean(string="Success SLA Ticket", readonly=True)
    sla_ids = fields.Many2many(
        comodel_name="helpdesk.sla",
        relation="helpdesk_sla_status",
        column1="ticket_id",
        column2="sla_id",
        string="SLAs",
        readonly=True,
    )
    sla_status_ids = fields.One2many(
        comodel_name="helpdesk.sla.status",
        related="ticket_id.sla_status_ids",
        string="SLA Statuses",
        readonly=True,
    )
    create_date = fields.Datetime(string="Created On", readonly=True)
    priority = fields.Selection(selection=TICKET_PRIORITIES, string="Priority", readonly=True)
    user_id = fields.Many2one(comodel_name="res.users", string="Assigned to", readonly=True)
    partner_id = fields.Many2one(comodel_name="res.partner", string="Customer", readonly=True)
    partner_name = fields.Char(string="Customer Name", readonly=True)
    partner_email = fields.Char(string="Customer Email", readonly=True)
    partner_phone = fields.Char(string="Customer Phone", readonly=True)
    stage_id = fields.Many2one(comodel_name="helpdesk.stage", string="Stage", readonly=True)
    sla_deadline = fields.Datetime(string="Ticket Deadline", readonly=True)
    ticket_deadline_hours = fields.Float(
        string="Working Hours until SLA Deadline",
        aggregator="avg",
        readonly=True,
    )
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
    active = fields.Boolean(string="Active", readonly=True)
    team_id = fields.Many2one(comodel_name="helpdesk.team", string="Helpdesk Team", readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", string="Company", readonly=True)
    message_is_follower = fields.Boolean(related="ticket_id.message_is_follower")
    kanban_state = fields.Selection(
        selection=[
            ("normal", "In Progress"),
            ("done", "Ready"),
            ("blocked", "Blocked"),
        ],
        string="Kanban State",
        readonly=True,
    )
    first_response_hours = fields.Float(
        string="Hours to First Response",
        aggregator="avg",
        readonly=True,
    )
    avg_response_hours = fields.Float(
        string="Average Hours to Respond",
        aggregator="avg",
        readonly=True,
    )

    def _select(self):
        return SQL(
            """
            SELECT
                ticket.id AS id,
                ticket.id AS ticket_id,
                ticket.description AS description,
                ticket.ticket_ref AS ticket_ref,
                ticket.name AS name,
                ticket.create_date AS create_date,
                ticket.priority AS priority,
                ticket.user_id AS user_id,
                ticket.partner_id AS partner_id,
                ticket.partner_name AS partner_name,
                ticket.partner_email AS partner_email,
                ticket.partner_phone AS partner_phone,
                ticket.stage_id AS stage_id,
                ticket.sla_deadline AS sla_deadline,
                NULLIF(ticket.sla_deadline_hours, 0) AS ticket_deadline_hours,
                NULLIF(ticket.close_hours, 0) AS ticket_close_hours,
                CASE
                    WHEN ticket.close_date IS NOT NULL THEN ticket.close_hours
                    ELSE EXTRACT(
                        EPOCH FROM ((NOW() AT TIME ZONE 'UTC') - ticket.create_date)
                    ) / 3600.0
                END AS ticket_open_hours,
                NULLIF(ticket.assign_hours, 0) AS ticket_assignation_hours,
                ticket.close_date AS close_date,
                ticket.assign_date AS assign_date,
                NULLIF(ticket.rating_last_value, 0) AS rating_last_value,
                AVG(rating.rating) AS rating_avg,
                ticket.active AS active,
                ticket.team_id AS team_id,
                ticket.company_id AS company_id,
                ticket.kanban_state AS kanban_state,
                NULLIF(ticket.first_response_hours, 0) AS first_response_hours,
                NULLIF(ticket.avg_response_hours, 0) AS avg_response_hours,
                CASE
                    WHEN COALESCE(team.use_sla, FALSE) AND (
                        ticket.sla_reached_late
                        OR (
                            NOT COALESCE(ticket.sla_reached, FALSE)
                            AND ticket.sla_deadline < (NOW() AT TIME ZONE 'UTC')
                        )
                    ) THEN TRUE
                    ELSE FALSE
                END AS sla_fail,
                CASE
                    WHEN COALESCE(team.use_sla, FALSE)
                        AND COALESCE(ticket.sla_reached, FALSE)
                        AND NOT COALESCE(ticket.sla_reached_late, FALSE)
                    THEN TRUE
                    ELSE FALSE
                END AS sla_success
            """
        )

    def _from(self):
        return SQL(
            """
            FROM helpdesk_ticket ticket
            LEFT JOIN helpdesk_team team ON team.id = ticket.team_id
            LEFT JOIN rating_rating rating
                ON rating.res_id = ticket.id
                AND rating.res_model = 'helpdesk.ticket'
                AND rating.consumed = TRUE
                AND rating.rating >= 1
            """
        )

    def _group_by(self):
        return SQL(
            """
            GROUP BY
                ticket.id,
                team.use_sla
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
