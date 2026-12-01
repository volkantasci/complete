# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from random import randint

from odoo import api, fields, models


class HelpdeskTag(models.Model):
    _name = "helpdesk.tag"
    _description = "Helpdesk Tags"
    _order = "name"

    def _pick_random_color(self):
        return randint(1, 11)

    name = fields.Char(string="Tag Name", required=True, translate=True)
    color = fields.Integer(string="Color Index", default=_pick_random_color)

    _name_uniq = models.Constraint(
        "UNIQUE(name)",
        "A helpdesk tag with this name already exists.",
    )

    @api.model
    def name_create(self, name):
        cleaned = (name or "").strip()
        if cleaned:
            existing = self.search([("name", "=ilike", cleaned)], limit=1)
            if existing:
                return existing.id, existing.display_name
        return super().name_create(name)


class HelpdeskTagAssignment(models.Model):
    _name = "helpdesk.tag.assignment"
    _description = "Helpdesk Tag Assignment"
    _order = "team_id, tag_id"

    team_id = fields.Many2one(
        "helpdesk.team",
        string="Helpdesk Team",
        ondelete="cascade",
        index=True,
    )
    tag_id = fields.Many2one(
        "helpdesk.tag",
        string="Tag",
        required=True,
        ondelete="cascade",
    )
    user_ids = fields.Many2many(
        "res.users",
        string="Assigned Users",
        required=True,
        domain="[('share', '=', False)]",
    )

    _tag_team_unique = models.Constraint(
        "UNIQUE(team_id, tag_id)",
        "Each tag can only have one assignment rule per team.",
    )
