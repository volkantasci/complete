# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models  # mps-clean


class MpsCellForecast(models.Model):  # mps-clean
    _name = 'mrp.product.forecast'  # mps-clean
    _description = 'Master Production Schedule Cell Override'  # mps-clean
    _order = 'date'

    production_schedule_id = fields.Many2one(  # mps-clean
        comodel_name='mrp.production.schedule',  # mps-clean
        string='Production Schedule',  # mps-clean
        required=True,
        index=True,
        ondelete='cascade',
    )
    date = fields.Date(
        string='Date',
        required=True,
        help='Day the override applies to, judged on the active period scale.',  # mps-clean
    )
    forecast_qty = fields.Float(  # mps-clean
        string='Forecast Quantity',  # mps-clean
        digits='Product Unit',
        help='Manual direct demand forecast entered by a planner.',  # mps-clean
    )
    replenish_qty = fields.Float(  # mps-clean
        string='Replenish Quantity',  # mps-clean
        digits='Product Unit',
        help='Manual replenishment amount replacing the computed need.',  # mps-clean
    )
    replenish_qty_updated = fields.Boolean(  # mps-clean
        string='Replenish Overridden',  # mps-clean
        default=False,
        help='Flagged once a planner edits the replenishment cell of a period.',  # mps-clean
    )
    procurement_launched = fields.Boolean(  # mps-clean
        string='Procurement Launched',  # mps-clean
        default=False,
        help='Set when a replenishment for this period has already been ordered.',  # mps-clean
    )
