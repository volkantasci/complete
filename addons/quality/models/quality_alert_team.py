# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from ast import literal_eval

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class CompleteQualityAlertTeam(models.Model):
    _name = "quality.alert.team"
    _description = "Quality Team"
    _inherit = ["mail.alias.mixin", "mail.thread"]
    _order = "sequence, id"

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(string="Color Index", default=1)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        index=True,
        default=lambda self: self.env.company,
    )
    alert_count = fields.Integer(string="Quality Alerts", compute="_calc_team_counters")
    check_count = fields.Integer(string="Checks In Progress", compute="_calc_team_counters")

    def _get_domain_for_check_count(self):
        return [("team_id", "in", self.ids), ("quality_state", "=", "none")]

    def _calc_team_counters(self):
        if not self.ids:
            for rec in self:
                rec.alert_count = 0
                rec.check_count = 0
            return
        open_alerts = self.env["quality.alert"]._read_group(
            [("team_id", "in", self.ids), ("stage_id.done", "=", False)],
            ["team_id"],
            ["__count"],
        )
        pending_checks = self.env["quality.check"]._read_group(
            self._get_domain_for_check_count(),
            ["team_id"],
            ["__count"],
        )
        alert_map = {team.id: count for team, count in open_alerts}
        check_map = {team.id: count for team, count in pending_checks}
        for rec in self:
            rec.alert_count = alert_map.get(rec.id, 0)
            rec.check_count = check_map.get(rec.id, 0)

    def _alias_get_creation_values(self):
        vals = super()._alias_get_creation_values()
        vals["alias_model_id"] = self.env["ir.model"]._get("quality.alert").id
        if self.id:
            defaults = literal_eval(vals.get("alias_defaults") or "{}")
            defaults["team_id"] = self.id
            vals["alias_defaults"] = repr(defaults)
        return vals

    @api.model
    def _get_quality_team(self, company_id=False):
        target_company = company_id or self.env.company.id
        team = self.search(
            [("company_id", "in", [target_company, False])],
            order="company_id asc, sequence asc, id asc",
            limit=1,
        )
        if not team:
            raise UserError(
                _("No Quality Team is configured for this company. Create one under Configuration.")
            )
        return team

    def action_open_quality_check_team(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Checks — %s", self.name),
            "res_model": "quality.check",
            "view_mode": "list,kanban,form,pivot,graph,calendar",
            "domain": [("team_id", "=", self.id)],
            "context": {
                "default_team_id": self.id,
                "search_default_team_id": self.id,
                "search_default_progress": 1,
            },
        }

    def action_open_quality_alert_team(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Alerts — %s", self.name),
            "res_model": "quality.alert",
            "view_mode": "kanban,list,form,pivot,graph,calendar",
            "domain": [("team_id", "=", self.id)],
            "context": {
                "default_team_id": self.id,
                "search_default_team_id": self.id,
            },
        }
