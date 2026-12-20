# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    weekly_days_at_office = fields.Float(
        string="Weekly Office Attendance",
        related="company_id.weekly_days_at_office",
        readonly=False,
    )
