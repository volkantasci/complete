# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class HelpdeskStageDeleteWizard(models.TransientModel):
    _name = "helpdesk.stage.delete.wizard"
    _description = "Helpdesk Stage Delete Wizard"

    team_ids = fields.Many2many(
        comodel_name="helpdesk.team",
        string="Helpdesk Teams",
        compute="_compute_team_ids",
        store=True,
        readonly=False,
    )
    stage_ids = fields.Many2many(
        comodel_name="helpdesk.stage",
        string="Stages To Delete",
    )
    ticket_count = fields.Integer(
        string="Number of Tickets",
        compute="_compute_ticket_count",
    )
    stages_active = fields.Boolean(
        string="Stages Active",
        compute="_compute_stages_active",
    )

    @api.depends("stage_ids", "stage_ids.team_ids")
    def _compute_team_ids(self):
        for wizard in self:
            wizard.team_ids = wizard.stage_ids.mapped("team_ids")

    @api.depends("stage_ids")
    def _compute_ticket_count(self):
        Ticket = self.env["helpdesk.ticket"].with_context(active_test=False)
        for wizard in self:
            if not wizard.stage_ids:
                wizard.ticket_count = 0
                continue
            wizard.ticket_count = Ticket.search_count([("stage_id", "in", wizard.stage_ids.ids)])

    @api.depends("stage_ids", "stage_ids.active")
    def _compute_stages_active(self):
        for wizard in self:
            wizard.stages_active = (
                all(wizard.stage_ids.mapped("active")) if wizard.stage_ids else True
            )

    def action_archive(self):
        self.ensure_one()
        if len(self.team_ids) <= 1:
            return self.action_confirm()
        view = self.env.ref("helpdesk.view_helpdesk_stage_delete_confirmation_wizard")
        return {
            "name": _("Archive Stage"),
            "type": "ir.actions.act_window",
            "res_model": "helpdesk.stage.delete.wizard",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
        }

    def action_confirm(self):
        self.ensure_one()
        Ticket = self.env["helpdesk.ticket"].with_context(active_test=False)
        tickets = Ticket.search([("stage_id", "in", self.stage_ids.ids), ("active", "=", True)])
        if tickets:
            tickets.write({"active": False})
        self.stage_ids.write({"active": False})
        return {"type": "ir.actions.act_window_close"}

    def action_unlink(self):
        self.ensure_one()
        self.stage_ids.unlink()
        return {"type": "ir.actions.act_window_close"}

    def action_unarchive_ticket(self):
        self.ensure_one()
        Ticket = self.env["helpdesk.ticket"].with_context(active_test=False)
        archived_tickets = Ticket.search(
            [("stage_id", "in", self.stage_ids.ids), ("active", "=", False)]
        )
        if archived_tickets:
            archived_tickets.write({"active": True})
        return {"type": "ir.actions.act_window_close"}
