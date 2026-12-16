# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class HrVersionAccount(models.Model):
    _inherit = "hr.version"

    analytic_distribution = fields.Json(
        string="Analytic Distribution",
        groups="hr.group_hr_user",
        widget="analytic_distribution",
        help="Analytic distribution copied from the salary rule onto the "
        "journal entry lines generated for this employee version.",
    )
