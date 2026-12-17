# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class LaborAnalyticLine(models.Model):
    _inherit = 'account.analytic.line'

    employee_id = (
        fields.Many2one(
            'hr.employee',
            string='Employee',
            index=True,
        )
    )
