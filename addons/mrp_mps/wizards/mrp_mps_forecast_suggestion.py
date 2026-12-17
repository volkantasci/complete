# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Suggest Forecasted Demand wizard for one or more MPS schedules."""
import json

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..models.mrp_production_schedule import format_period_label

PERIOD_SCALE_KEYS = {
    'year': 12.0,
    'month': 1.0,
    'week': 7.0 / (365.25 / 12.0),
    'day': 1.0 / (365.25 / 12.0),
}

BASIS_TO_MONTHLY_CONTEXT = {
    '30_days': 'actual_demand',
    'three_months': 'three_months',
    'one_year': 'one_year',
}


class MpsForecastSuggestionWizard(models.TransientModel):
    _name = 'mrp.mps.forecast.suggestion'
    _description = 'Suggest Forecasted Demand'

    mrp_mps_ids = fields.Many2many(
        comodel_name='mrp.production.schedule',
        string='Production Schedules',
    )
    product_id = fields.Many2one(
        comodel_name='product.product',
        string='Product',
        compute='_compute_product_id',
    )
    period = fields.Integer(
        string='Period',
        default=1,
        help='One-based period index; zero applies the suggestion to every period.',
    )
    based_on = fields.Selection(
        selection=[
            ('actual_demand', 'Actual Demand'),
            ('last_year', 'Last Year'),
            ('30_days', 'Last 30 Days'),
            ('three_months', 'Last 3 Months'),
            ('one_year', 'Last 12 Months'),
        ],
        string='Based on',
        required=True,
        default='last_year',
    )
    percent_factor = fields.Integer(
        string='Percentage',
        default=100,
        required=True,
    )
    quantity = fields.Float(
        string='Suggested Quantity',
        digits='Product Unit',
        compute='_compute_quantity',
    )
    quantity_before_scale = fields.Float(
        string='Base Quantity',
        digits='Product Unit',
        compute='_compute_quantity',
    )
    preview_text = fields.Char(string='Preview', compute='_compute_quantity')
    period_choices_json = fields.Char(
        string='Period Choices',
        compute='_compute_period_choices_json',
        store=True,
    )

    @api.constrains('percent_factor')
    def _check_percent_factor(self):
        for wizard in self:
            if wizard.percent_factor < 0:
                raise ValidationError(
                    _('The scaling percentage cannot be negative.')
                )

    @api.depends('mrp_mps_ids')
    def _compute_product_id(self):
        for wizard in self:
            if len(wizard.mrp_mps_ids) == 1:
                wizard.product_id = wizard.mrp_mps_ids.product_id
            else:
                wizard.product_id = False

    def _active_scale(self):
        self.ensure_one()
        return self.env.company.manufacturing_period or 'month'

    def _origin_schedule(self):
        self.ensure_one()
        origins = self.mrp_mps_ids._origin
        if origins:
            return origins[:1]
        return self.mrp_mps_ids[:1]

    def _schedule_rows_for(self, schedule, period_scale):
        if not schedule:
            return []
        state = schedule.get_production_schedule_view_state(
            period_scale=period_scale
        )
        return (state.get(schedule.id) or {}).get('rows', [])

    def _schedule_rows(self, period_scale):
        self.ensure_one()
        return self._schedule_rows_for(self._origin_schedule(), period_scale)

    def _schedule_quantities(self, schedule, period_scale):
        self.ensure_one()
        rows = self._schedule_rows_for(schedule, period_scale)
        if not rows:
            return []
        if self.based_on in ('actual_demand', 'last_year'):
            if self.based_on == 'actual_demand':
                key = 'outgoing_qty'
            else:
                key = 'outgoing_qty_year_minus_1'
            return [row.get(key, 0.0) for row in rows]
        per_period = self._monthly_base(schedule, period_scale)
        return [per_period for _row in rows]

    def _get_suggestion_quantities(self, period_scale=None):
        """Return per-period base quantities before percentage scaling."""
        self.ensure_one()
        period_scale = period_scale or self._active_scale()
        return self._schedule_quantities(
            self._origin_schedule(), period_scale
        )

    def _monthly_base(self, schedule, period_scale):
        self.ensure_one()
        ctx_key = BASIS_TO_MONTHLY_CONTEXT.get(
            self.based_on, 'actual_demand'
        )
        product = schedule.product_id.with_context(
            suggest_based_on=ctx_key,
            warehouse_id=schedule.warehouse_id.id,
        )
        monthly = product.monthly_demand or 0.0
        factor = PERIOD_SCALE_KEYS.get(period_scale, 1.0)
        return monthly * factor

    def _selected_indices(self, count):
        self.ensure_one()
        if not self.period:
            return list(range(count))
        index = int(self.period) - 1
        if index < 0 or index >= count:
            return []
        return [index]

    def _computed_totals(self):
        self.ensure_one()
        period_scale = self._active_scale()
        quantities = self._get_suggestion_quantities(period_scale)
        indices = self._selected_indices(len(quantities))
        before = sum(quantities[i] for i in indices)
        after = before * (self.percent_factor or 0) / 100.0
        return before, after

    @api.depends('mrp_mps_ids', 'period', 'based_on', 'percent_factor')
    def _compute_quantity(self):
        for wizard in self:
            before, after = wizard._computed_totals()
            wizard.quantity_before_scale = before
            wizard.quantity = after
            factor = wizard.percent_factor or 0
            wizard.preview_text = (
                f'{before:.2f} units x {factor:d} % = {after:.2f} units'
            )

    @api.depends('mrp_mps_ids')
    def _compute_period_choices_json(self):
        company = self.env.company
        scale = company.manufacturing_period or 'month'
        spans = company._get_date_range(force_period=scale)
        choices = [
            {
                'date_index': index,
                'period_label': format_period_label(start, stop, scale),
            }
            for index, (start, stop) in enumerate(spans)
        ]
        payload = json.dumps(choices)
        for wizard in self:
            wizard.period_choices_json = payload

    def apply_forecast_quantity_suggestion(self):
        self.ensure_one()
        if self.percent_factor < 0:
            raise ValidationError(
                _('The scaling percentage cannot be negative.')
            )
        period_scale = self.env.company.manufacturing_period or 'month'
        factor = (self.percent_factor or 0) / 100.0
        for schedule in self.mrp_mps_ids:
            origin = schedule._origin or schedule
            quantities = self._schedule_quantities(origin, period_scale)
            indices = self._selected_indices(len(quantities))
            for index in indices:
                if index < len(quantities):
                    base = quantities[index]
                else:
                    base = 0.0
                target = base * factor
                if target > 0:
                    rounded = origin.uom_id.round(
                        target, rounding_method='UP'
                    )
                else:
                    rounded = 0.0
                origin.set_forecast_qty(
                    index, rounded, period_scale=period_scale
                )
        return {'type': 'ir.actions.act_window_close'}

    @api.model
    def action_open_suggest_forecasted_form_view(self, mps_ids):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Suggest Forecasted Demand'),
            'res_model': 'mrp.mps.forecast.suggestion',
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {
                'default_mrp_mps_ids': [(6, 0, list(mps_ids or []))],
                'default_period': 1,
                'default_based_on': 'actual_demand',
            },
        }
