# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models


class MeetingRoomOffice(models.Model):
    _name = "room.office"
    _description = "Meeting Room Office"
    _order = "name, id"

    name = fields.Char(
        string="Office Name",
        required=True,
        translate=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    room_properties_definition = fields.PropertiesDefinition(
        string="Room Properties",
    )

    @api.depends("name", "company_id.name")
    def _compute_display_name(self) -> None:
        for office in self:
            parts = [val for val in (office.name, office.company_id.name) if val]
            office.display_name = " - ".join(parts)
