# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class MpsResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    manufacturing_period = fields.Selection(
        related='company_id.manufacturing_period', readonly=False
    )
    manufacturing_period_to_display_year = fields.Integer(
        related='company_id.manufacturing_period_to_display_year',
        readonly=False,
    )
    manufacturing_period_to_display_month = fields.Integer(
        related='company_id.manufacturing_period_to_display_month',
        readonly=False,
    )
    manufacturing_period_to_display_week = fields.Integer(
        related='company_id.manufacturing_period_to_display_week',
        readonly=False,
    )
    manufacturing_period_to_display_day = fields.Integer(
        related='company_id.manufacturing_period_to_display_day',
        readonly=False,
    )