# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    followup_auto_reminder = fields.Boolean(
        related="company_id.followup_auto_reminder", readonly=False
    )
