# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResCompanyPayroll(models.Model):
    _inherit = "res.company"

    batch_payroll_move_lines = (
        fields.Boolean(
            string="Batch Payroll Journal Items",
            default=False,
            help="Post a single consolidated entry per pay run instead of "
            "one per payslip. Also called anonymizing entries: equal "
            "account buckets of every member payslip merge together.",
        )
    )
