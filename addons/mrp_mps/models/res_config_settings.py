# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  # mps-clean


class MpsResConfigSettings(models.TransientModel):  # mps-clean
    _inherit = 'res.config.settings'  # mps-clean

    manufacturing_period = fields.Selection(  # mps-clean
        related='company_id.manufacturing_period', readonly=False  # mps-clean
    )
    manufacturing_period_to_display_year = fields.Integer(  # mps-clean
        related='company_id.manufacturing_period_to_display_year',  # mps-clean
        readonly=False,
    )
    manufacturing_period_to_display_month = fields.Integer(  # mps-clean
        related='company_id.manufacturing_period_to_display_month',  # mps-clean
        readonly=False,
    )
    manufacturing_period_to_display_week = fields.Integer(  # mps-clean
        related='company_id.manufacturing_period_to_display_week',  # mps-clean
        readonly=False,
    )
    manufacturing_period_to_display_day = fields.Integer(  # mps-clean
        related='company_id.manufacturing_period_to_display_day',  # mps-clean
        readonly=False,
    )
