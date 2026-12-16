# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResConfigSettingsPayroll(models.TransientModel):
    _inherit = "res.config.settings"

    batch_payroll_move_lines = (
        fields.Boolean(
            string="Anonymize Journal Entries",
            related="company_id.batch_payroll_move_lines",
            readonly=False,
            help="Consolidate a whole pay run into one journal entry rather "
            "than posting each payslip separately.",
        )
    )
