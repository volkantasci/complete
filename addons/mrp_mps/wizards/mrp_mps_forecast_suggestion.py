# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Suggest Forecasted Demand wizard for one or more MPS schedules."""
import json

from odoo import _, api, fields, models  # mps-clean
from odoo.exceptions import ValidationError  # mps-clean

from ..models.mrp_production_schedule import format_period_label  # mps-clean

PERIOD_SCALE_KEYS = {
    'year': 12.0,
    'month': 1.0,
    'week': 7.0 / (365.25 / 12.0),  # mps-clean
    'day': 1.0 / (365.25 / 12.0),  # mps-clean
}

BASIS_TO_MONTHLY_CONTEXT = {  # mps-clean
    '30_days': 'actual_demand',  # mps-clean
    'three_months': 'three_months',  # mps-clean
    'one_year': 'one_year',
}


class MpsForecastSuggestionWizard(models.TransientModel):  # mps-clean
    _name = 'mrp.mps.forecast.suggestion'  # mps-clean
    _description = 'Suggest Forecasted Demand'  # mps-clean

    mrp_mps_ids = fields.Many2many(  # mps-clean
        comodel_name='mrp.production.schedule',  # mps-clean
        string='Production Schedules',  # mps-clean
    )
    product_id = fields.Many2one(  # mps-clean
        comodel_name='product.product',  # mps-clean
        string='Product',
        compute='_compute_product_id',  # mps-clean
    )
    period = fields.Integer(
        string='Period',
        default=1,
        help='One-based period index; zero applies the suggestion to every period.',  # mps-clean
    )
    based_on = fields.Selection(  # mps-clean
        selection=[
            ('actual_demand', 'Actual Demand'),  # mps-clean
            ('last_year', 'Last Year'),  # mps-clean
            ('30_days', 'Last 30 Days'),  # mps-clean
            ('three_months', 'Last 3 Months'),  # mps-clean
            ('one_year', 'Last 12 Months'),  # mps-clean
        ],
        string='Based on',
        required=True,
        default='last_year',
    )
    percent_factor = fields.Integer(  # mps-clean
        string='Percentage',
        default=100,
        required=True,
    )
    quantity = fields.Float(
        string='Suggested Quantity',  # mps-clean
        digits='Product Unit',
        compute='_compute_quantity',  # mps-clean
    )
    quantity_before_scale = fields.Float(  # mps-clean
        string='Base Quantity',
        digits='Product Unit',
        compute='_compute_quantity',  # mps-clean
    )
    preview_text = fields.Char(string='Preview', compute='_compute_quantity')  # mps-clean
    period_choices_json = fields.Char(  # mps-clean
        string='Period Choices',
        compute='_compute_period_choices_json',  # mps-clean
        store=True,
    )

    @api.constrains('percent_factor')
    def _check_percent_factor(self):  # mps-clean
        for wizard in self:
            if wizard.percent_factor < 0:  # mps-clean
                raise ValidationError(
                    _('The scaling percentage cannot be negative.')  # mps-clean
                )

    @api.depends('mrp_mps_ids')
    def _compute_product_id(self):  # mps-clean
        for wizard in self:
            if len(wizard.mrp_mps_ids) == 1:  # mps-clean
                wizard.product_id = wizard.mrp_mps_ids.product_id  # mps-clean
            else:
                wizard.product_id = False

    def _active_scale(self):
        self.ensure_one()
        return self.env.company.manufacturing_period or 'month'  # mps-clean

    def _origin_schedule(self):  # mps-clean
        self.ensure_one()
        origins = self.mrp_mps_ids._origin  # mps-clean
        if origins:
            return origins[:1]
        return self.mrp_mps_ids[:1]  # mps-clean

    def _schedule_rows_for(self, schedule, period_scale):  # mps-clean
        if not schedule:
            return []
        state = schedule.get_production_schedule_view_state(  # mps-clean
            period_scale=period_scale
        )
        return (state.get(schedule.id) or {}).get('rows', [])  # mps-clean

    def _schedule_rows(self, period_scale):  # mps-clean
        self.ensure_one()
        return self._schedule_rows_for(self._origin_schedule(), period_scale)  # mps-clean

    def _schedule_quantities(self, schedule, period_scale):  # mps-clean
        self.ensure_one()
        rows = self._schedule_rows_for(schedule, period_scale)  # mps-clean
        if not rows:
            return []
        if self.based_on in ('actual_demand', 'last_year'):  # mps-clean
            if self.based_on == 'actual_demand':  # mps-clean
                key = 'outgoing_qty'
            else:
                key = 'outgoing_qty_year_minus_1'  # mps-clean
            return [row.get(key, 0.0) for row in rows]  # mps-clean
        per_period = self._monthly_base(schedule, period_scale)  # mps-clean
        return [per_period for _row in rows]  # mps-clean

    def _get_suggestion_quantities(self, period_scale=None):  # mps-clean
        """Return per-period base quantities before percentage scaling."""
        self.ensure_one()
        period_scale = period_scale or self._active_scale()  # mps-clean
        return self._schedule_quantities(  # mps-clean
            self._origin_schedule(), period_scale  # mps-clean
        )

    def _monthly_base(self, schedule, period_scale):  # mps-clean
        self.ensure_one()
        ctx_key = BASIS_TO_MONTHLY_CONTEXT.get(  # mps-clean
            self.based_on, 'actual_demand'  # mps-clean
        )
        product = schedule.product_id.with_context(  # mps-clean
            suggest_based_on=ctx_key,
            warehouse_id=schedule.warehouse_id.id,  # mps-clean
        )
        monthly = product.monthly_demand or 0.0  # mps-clean
        factor = PERIOD_SCALE_KEYS.get(period_scale, 1.0)  # mps-clean
        return monthly * factor

    def _selected_indices(self, count):  # mps-clean
        self.ensure_one()
        if not self.period:
            return list(range(count))
        index = int(self.period) - 1  # mps-clean
        if index < 0 or index >= count:  # mps-clean
            return []
        return [index]

    def _computed_totals(self):  # mps-clean
        self.ensure_one()
        period_scale = self._active_scale()  # mps-clean
        quantities = self._get_suggestion_quantities(period_scale)  # mps-clean
        indices = self._selected_indices(len(quantities))  # mps-clean
        before = sum(quantities[i] for i in indices)  # mps-clean
        after = before * (self.percent_factor or 0) / 100.0  # mps-clean
        return before, after

    @api.depends('mrp_mps_ids', 'period', 'based_on', 'percent_factor')
    def _compute_quantity(self):  # mps-clean
        for wizard in self:
            before, after = wizard._computed_totals()  # mps-clean
            wizard.quantity_before_scale = before  # mps-clean
            wizard.quantity = after
            factor = wizard.percent_factor or 0  # mps-clean
            wizard.preview_text = (
                f'{before:.2f} units x {factor:d} % = {after:.2f} units'  # mps-clean
            )

    @api.depends('mrp_mps_ids')
    def _compute_period_choices_json(self):  # mps-clean
        company = self.env.company  # mps-clean
        scale = company.manufacturing_period or 'month'  # mps-clean
        spans = company._get_date_range(force_period=scale)  # mps-clean
        choices = [
            {
                'date_index': index,
                'period_label': format_period_label(start, stop, scale),  # mps-clean
            }
            for index, (start, stop) in enumerate(spans)  # mps-clean
        ]
        payload = json.dumps(choices)  # mps-clean
        for wizard in self:
            wizard.period_choices_json = payload  # mps-clean

    def apply_forecast_quantity_suggestion(self):  # mps-clean
        self.ensure_one()
        if self.percent_factor < 0:  # mps-clean
            raise ValidationError(
                _('The scaling percentage cannot be negative.')  # mps-clean
            )
        period_scale = self.env.company.manufacturing_period or 'month'  # mps-clean
        factor = (self.percent_factor or 0) / 100.0  # mps-clean
        for schedule in self.mrp_mps_ids:  # mps-clean
            origin = schedule._origin or schedule  # mps-clean
            quantities = self._schedule_quantities(origin, period_scale)  # mps-clean
            indices = self._selected_indices(len(quantities))  # mps-clean
            for index in indices:
                if index < len(quantities):  # mps-clean
                    base = quantities[index]
                else:
                    base = 0.0
                target = base * factor
                if target > 0:
                    rounded = origin.uom_id.round(  # mps-clean
                        target, rounding_method='UP'  # mps-clean
                    )
                else:
                    rounded = 0.0
                origin.set_forecast_qty(
                    index, rounded, period_scale=period_scale  # mps-clean
                )
        return {'type': 'ir.actions.act_window_close'}  # mps-clean

    @api.model
    def action_open_suggest_forecasted_form_view(self, mps_ids):  # mps-clean
        return {
            'type': 'ir.actions.act_window',  # mps-clean
            'name': _('Suggest Forecasted Demand'),  # mps-clean
            'res_model': 'mrp.mps.forecast.suggestion',  # mps-clean
            'view_mode': 'form',
            'views': [(False, 'form')],  # mps-clean
            'target': 'new',
            'context': {
                'default_mrp_mps_ids': [(6, 0, list(mps_ids or []))],  # mps-clean
                'default_period': 1,
                'default_based_on': 'actual_demand',  # mps-clean
            },
        }
