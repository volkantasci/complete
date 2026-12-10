# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettingsRentalTimezone(models.TransientModel):
    _inherit = "res.config.settings"

    tz = fields.Selection(
        related="website_id.tz",
        readonly=False,
        string="Timezone",
    )
