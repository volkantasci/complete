# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import random

from odoo import fields, models


class CompletePlanningRole(models.Model):
    _name = "planning.role"
    _description = "Shift Role"
    _order = "sequence asc, id asc"

    active = fields.Boolean(default=True)
    name = fields.Char(string="Name", required=True, translate=True)
    color = fields.Integer(string="Color", default=lambda self: random.randint(1, 11))
    resource_ids = fields.Many2many(
        comodel_name="resource.resource",
        relation="resource_resource_planning_role_rel",
        column1="planning_role_id",
        column2="resource_resource_id",
        string="Resources",
    )
    sequence = fields.Integer(string="Sequence", default=0)
    slot_properties_definition = fields.PropertiesDefinition("Shift Properties")
