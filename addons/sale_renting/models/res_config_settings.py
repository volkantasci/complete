# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class RentingConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    rental_resource_calendar_id = fields.Many2one(
        comodel_name="resource.calendar",
        related="company_id.rental_resource_calendar_id",
        readonly=False,
        string="Rental Calendar",
    )
