# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class EsgActivityType(models.Model,):
    _name = "esg.activity.type"
    _description = "ESG Activity Type"
    _order = "name, id"

    name = fields.Char(string="Activity Type", required=True, translate=True)

    _name_unique = models.Constraint("unique(name)", "The activity type name must be unique.")
