# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class HelpdeskStage(models.Model):
    _name = "helpdesk.stage"
    _description = "Helpdesk Stage"
    _order = "sequence, id"

    def _default_stage_team_ids(self):
        default_team = self.env.context.get("default_team_id")
        if default_team:
            return [(4, default_team, 0)]
        return False

    active = fields.Boolean(string="Active", default=True)
    name = fields.Char(string="Stage Name", required=True, translate=True)
    description = fields.Text(string="Description", translate=True)
    sequence = fields.Integer(string="Sequence", default=10)
    fold = fields.Boolean(
        string="Fold by Default",
        default=False,
        help="Tickets placed in a folded stage are considered closed and collapsed in Kanban.",
    )
    team_ids = fields.Many2many(
        "helpdesk.team",
        relation="team_stage_rel",
        column1="stage_id",
        column2="team_id",
        string="Helpdesk Teams",
        required=True,
        default=_default_stage_team_ids,
    )
    template_id = fields.Many2one(
        "mail.template",
        string="Email Template",
        domain="[('model', '=', 'helpdesk.ticket')]",
        help="When set, automatically emails the customer upon a ticket entering this stage.",
    )
    rotting_threshold_days = fields.Integer(
        string="Rotting in",
        default=0,
        help=(
            "Mark open tickets as stale after staying in this stage "
            "for this many days (0 disables)."
        ),
    )
    legend_blocked = fields.Char(
        string="Red Kanban Label",
        default=lambda self: _("Blocked"),
        required=True,
        translate=True,
    )
    legend_done = fields.Char(
        string="Green Kanban Label",
        default=lambda self: _("Ready"),
        required=True,
        translate=True,
    )
    legend_normal = fields.Char(
        string="Grey Kanban Label",
        default=lambda self: _("In Progress"),
        required=True,
        translate=True,
    )
    rating_active = fields.Boolean(
        string="Ask for Ratings",
        default=False,
        help="Send a satisfaction rating request email when a ticket reaches this stage.",
    )
    rating_template_id = fields.Many2one(
        "mail.template",
        string="Rating Email",
        domain="[('model', '=', 'helpdesk.ticket')]",
        help="Email template used to invite customers to rate the ticket when entering this stage.",
    )
    ticket_count = fields.Integer(
        string="Tickets",
        compute="_calc_stage_ticket_count",
    )

    @api.onchange("rating_active")
    def _onchange_rating_active(self):
        if self.rating_active and not self.rating_template_id:
            tpl = self.env.ref(
                "helpdesk.rating_ticket_request_email_template",
                raise_if_not_found=False,
            )
            if tpl:
                self.rating_template_id = tpl

    def _calc_stage_ticket_count(self):
        grouped = self.env["helpdesk.ticket"]._read_group(
            [("stage_id", "in", self.ids)],
            ["stage_id"],
            ["__count"],
        )
        counts = {stage.id: count for stage, count in grouped}
        for stage in self:
            stage.ticket_count = counts.get(stage.id, 0)

    def write(self, vals):
        old_teams = {stage.id: stage.team_ids for stage in self} if "team_ids" in vals else {}
        res = super().write(vals)
        if old_teams:
            self._clean_removed_team_sla_exclusions(old_teams)
        if "active" in vals and not vals["active"]:
            self.env["helpdesk.ticket"].sudo().search([("stage_id", "in", self.ids)]).write(
                {"active": False}
            )
        return res

    def _clean_removed_team_sla_exclusions(self, old_teams):
        """Drop this stage from the excluded stages of the removed teams' policies."""
        Sla = self.env["helpdesk.sla"].sudo().with_context(active_test=False)
        for stage in self:
            previous = old_teams.get(stage.id, self.env["helpdesk.team"])
            removed_team_ids = set(previous.ids) - set(stage.team_ids.ids)
            if not removed_team_ids:
                continue
            policies = Sla.search(
                [
                    ("team_id", "in", list(removed_team_ids)),
                    ("exclude_stage_ids", "in", [stage.id]),
                ]
            )
            for policy in policies:
                policy.write({"exclude_stage_ids": [(3, stage.id)]})

    def action_unarchive(self):
        res = super().action_unarchive()
        archived_tickets = (
            self.env["helpdesk.ticket"]
            .with_context(active_test=False)
            .search_count([("stage_id", "in", self.ids), ("active", "=", False)])
        )
        if archived_tickets:
            wizard = self.env["helpdesk.stage.delete.wizard"].create(
                {
                    "stage_ids": [(6, 0, self.ids)],
                    "team_ids": [(6, 0, self.team_ids.ids)],
                }
            )
            view_id = self.env.ref("helpdesk.view_helpdesk_stage_unarchive_wizard").id
            return {
                "name": _("Unarchive Tickets"),
                "type": "ir.actions.act_window",
                "res_model": "helpdesk.stage.delete.wizard",
                "res_id": wizard.id,
                "view_mode": "form",
                "views": [(view_id, "form")],
                "view_id": view_id,
                "target": "new",
            }
        return res

    def action_unlink_wizard(self, stage_view=False):
        self = self.with_context(active_test=False)
        wizard = self.env["helpdesk.stage.delete.wizard"].create(
            {
                "stage_ids": [(6, 0, self.ids)],
                "team_ids": [(6, 0, self.team_ids.ids)],
            }
        )
        context = dict(self.env.context, stage_view=stage_view)
        view_id = self.env.ref("helpdesk.view_helpdesk_stage_delete_wizard").id
        return {
            "name": _("Delete Stage"),
            "type": "ir.actions.act_window",
            "res_model": "helpdesk.stage.delete.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [(view_id, "form")],
            "view_id": view_id,
            "target": "new",
            "context": context,
        }

    def action_open_helpdesk_ticket(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "helpdesk.helpdesk_ticket_action_main_tree"
        )
        action["domain"] = [("stage_id", "=", self.id)]
        action["context"] = {"default_stage_id": self.id}
        return action
