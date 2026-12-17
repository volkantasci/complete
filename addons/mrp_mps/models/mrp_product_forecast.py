# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class MpsCellForecast(models.Model):
    _name = 'mrp.product.forecast'
    _description = 'Master Production Schedule Cell Override'
    _order = 'date'

    production_schedule_id = fields.Many2one(
        comodel_name='mrp.production.schedule',
        string='Production Schedule',
        required=True,
        index=True,
        ondelete='cascade',
    )
    date = fields.Date(
        string='Date',
        required=True,
        help='Day the override applies to, judged on the active period scale.',
    )
    forecast_qty = fields.Float(
        string='Forecast Quantity',
        digits='Product Unit',
        help='Manual direct demand forecast entered by a planner.',
    )
    replenish_qty = fields.Float(
        string='Replenish Quantity',
        digits='Product Unit',
        help='Manual replenishment amount replacing the computed need.',
    )
    replenish_qty_updated = fields.Boolean(
        string='Replenish Overridden',
        default=False,
        help='Flagged once a planner edits the replenishment cell of a period.',
    )
    procurement_launched = fields.Boolean(
        string='Procurement Launched',
        default=False,
        help='Set when a replenishment for this period has already been ordered.',
    )