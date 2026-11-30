# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    timesheet_timer_min_minutes = fields.Integer(
        related="company_id.timesheet_timer_min_minutes",
        readonly=False,
    )
    timesheet_timer_rounding_minutes = fields.Integer(
        related="company_id.timesheet_timer_rounding_minutes",
        readonly=False,
    )
