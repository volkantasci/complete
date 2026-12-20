# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    weekly_days_at_office = fields.Float(
        string="Weekly Office Attendance",
        default=3.0,
    )

    _weekly_days_at_office_range = models.Constraint(
        "CHECK(weekly_days_at_office BETWEEN 0 AND 7)",
        "Weekly office attendance must be between 0 and 7 days per week.",
    )
