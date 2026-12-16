# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResCompanyPayroll(models.Model):
    _inherit = "res.company"

    batch_payroll_move_lines = fields.Boolean(
        string="Batch Payroll Journal Items",
        default=False,
        help="Post one consolidated journal entry per pay run instead of "
        "one entry per payslip. Also known as anonymizing journal "
        "entries: identical account buckets of all member payslips are "
        "merged into a single entry.",
    )
