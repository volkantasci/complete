# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Company-level period grid settings for the MPS workspace."""
from dateutil.relativedelta import relativedelta
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

PERIOD_SELECTION = [
    ('year', 'Yearly'),
    ('month', 'Monthly'),
    ('week', 'Weekly'),
    ('day', 'Daily'),
]
SCALE_FIELDS = {
    'year': 'manufacturing_period_to_display_year',
    'month': 'manufacturing_period_to_display_month',
    'week': 'manufacturing_period_to_display_week',
    'day': 'manufacturing_period_to_display_day',
}
# (suffix, label, default visible)
ROW_DISPLAY_FLAGS = [
    ('starting_inventory', 'Starting Inventory', True),
    ('demand_forecast', 'Demand Forecast', True),
    ('actual_demand', 'Actual Demand', False),
    ('actual_demand_year_minus_1', 'Actual Demand Y-1', False),
    ('actual_demand_year_minus_2', 'Actual Demand Y-2', False),
    ('indirect_demand', 'Indirect Demand Forecast', True),
    ('indirect_actual_demand', 'Indirect Actual Demand', False),
    ('to_replenish', 'To Replenish', True),
    ('actual_replenishment', 'Actual Replenishment', False),
    ('safety_stock', 'Forecasted Stock', True),
    ('available_to_promise', 'Available to Promise', False),
]
DISPLAY_PREFIX = 'mrp_mps_show_'


def period_floor(day, scale):
    """First calendar day of the period containing a day."""
    if scale == 'year':
        return day.replace(month=1, day=1)
    if scale == 'month':
        return day.replace(day=1)
    if scale == 'week':
        return day - relativedelta(days=day.isoweekday() - 1)
    return day


def period_step(day, scale, direction=1):
    """Shift a period start forward or backward by whole periods."""
    if scale == 'year':
        return day + relativedelta(years=direction)
    if scale == 'month':
        return day + relativedelta(months=direction)
    if scale == 'week':
        return day + relativedelta(weeks=direction)
    return day + relativedelta(days=direction)


def period_end(start, scale):
    return period_step(start, scale, 1) - relativedelta(days=1)


def period_bounds(day, scale):
    start = period_floor(day, scale)
    return start, period_end(start, scale)


def enumerate_periods(first_start, scale, count):
    """Yield consecutive period spans from a period start."""
    spans = []
    cursor = period_floor(first_start, scale)
    for _index in range(max(int(count), 1)):
        spans.append((cursor, period_end(cursor, scale)))
        cursor = period_step(cursor, scale, 1)
    return spans


class MpsCompany(models.Model):
    _inherit = 'res.company'

    manufacturing_period = fields.Selection(
        selection=PERIOD_SELECTION,
        string='Default Time Range',
        default='month',
        required=True,
        help='Default period granularity of the schedule grid.',
    )
    manufacturing_period_to_display_year = fields.Integer(
        string='Yearly Periods', default=3, required=True,
    )
    manufacturing_period_to_display_month = fields.Integer(
        string='Monthly Periods', default=12, required=True,
    )
    manufacturing_period_to_display_week = fields.Integer(
        string='Weekly Periods', default=12, required=True,
    )
    manufacturing_period_to_display_day = fields.Integer(
        string='Daily Periods', default=30, required=True,
    )
    mrp_mps_show_starting_inventory = fields.Boolean(
        string='Show Starting Inventory', default=True,
    )
    mrp_mps_show_demand_forecast = fields.Boolean(
        string='Show Demand Forecast', default=True,
    )
    mrp_mps_show_actual_demand = fields.Boolean(
        string='Show Actual Demand', default=False,
    )
    mrp_mps_show_actual_demand_year_minus_1 = fields.Boolean(
        string='Show Actual Demand Y-1', default=False,
    )
    mrp_mps_show_actual_demand_year_minus_2 = fields.Boolean(
        string='Show Actual Demand Y-2', default=False,
    )
    mrp_mps_show_indirect_demand = fields.Boolean(
        string='Show Indirect Demand Forecast', default=True,
    )
    mrp_mps_show_indirect_actual_demand = fields.Boolean(
        string='Show Indirect Actual Demand', default=False,
    )
    mrp_mps_show_to_replenish = fields.Boolean(
        string='Show To Replenish', default=True,
    )
    mrp_mps_show_actual_replenishment = fields.Boolean(
        string='Show Actual Replenishment', default=False,
    )
    mrp_mps_show_safety_stock = fields.Boolean(
        string='Show Forecasted Stock', default=True,
    )
    mrp_mps_show_available_to_promise = fields.Boolean(
        string='Show Available to Promise', default=False,
    )

    _manufacturing_period_counts_positive = models.Constraint(
        'check (manufacturing_period_to_display_year >= 1 '
        'and manufacturing_period_to_display_month >= 1 '
        'and manufacturing_period_to_display_week >= 1 '
        'and manufacturing_period_to_display_day >= 1)',
        'The number of periods to display must be at least one.',
    )

    @api.constrains(
        'manufacturing_period_to_display_year',
        'manufacturing_period_to_display_month',
        'manufacturing_period_to_display_week',
        'manufacturing_period_to_display_day',
    )
    def _check_period_counts(self):
        for company in self:
            counts = (
                company.manufacturing_period_to_display_year,
                company.manufacturing_period_to_display_month,
                company.manufacturing_period_to_display_week,
                company.manufacturing_period_to_display_day,
            )
            if any(count < 1 for count in counts):
                raise ValidationError(
                    _('Each period scale must display at least one period.')
                )

    @api.model
    def _is_field_mps_display_group(self, fname):
        return bool(fname and fname.startswith(DISPLAY_PREFIX))

    def _mps_clean_display_vals(self, vals):
        allowed = {
            DISPLAY_PREFIX + flag
            for flag, _label, _default in ROW_DISPLAY_FLAGS
        }
        display_vals = {
            key: value
            for key, value in vals.items()
            if self._is_field_mps_display_group(key) and key in allowed
        }
        other_vals = {
            key: value
            for key, value in vals.items()
            if not self._is_field_mps_display_group(key)
        }
        return display_vals, other_vals

    def write(self, vals):
        toggles = any(self._is_field_mps_display_group(key) for key in vals)
        if not toggles:
            return super().write(vals)
        if not self.env.user.has_group('mrp.group_mrp_manager'):
            raise AccessError(
                _('Only manufacturing managers can change schedule row visibility.')
            )
        display_vals, other_vals = self._mps_clean_display_vals(vals)
        if other_vals:
            super().write(other_vals)
        if display_vals:
            super(MpsCompany, self.sudo()).write(display_vals)
        return True

    @api.model
    def save_company_settings(self, vals):
        """Persist grid settings sent by the client workspace for the current company."""
        if not self.env.user.has_group('mrp.group_mrp_manager'):
            raise AccessError(
                _('Only manufacturing managers can change schedule row visibility.')
            )
        allowed = {'manufacturing_period'}
        allowed |= {
            DISPLAY_PREFIX + flag for flag, _label, _default in ROW_DISPLAY_FLAGS
        }
        allowed |= set(SCALE_FIELDS.values())
        clean = {
            key: value
            for key, value in (vals or {}).items()
            if key in allowed
        }
        if clean:
            self.env.company.sudo().write(clean)
        return True

    def _mps_scale(self, force_period=False):
        self.ensure_one()
        return force_period or self.manufacturing_period or 'month'

    def _mps_scale_count(self, scale):
        self.ensure_one()
        return max(int(self[SCALE_FIELDS[scale]] or 1), 1)

    def _get_date_range(self, years=False, force_period=False):
        """Return visible period spans of this company as (start, stop) pairs."""
        self.ensure_one()
        scale = self._mps_scale(force_period)
        today = fields.Date.context_today(self)
        spans = enumerate_periods(today, scale, self._mps_scale_count(scale))
        if not years:
            return spans
        year_spans = []
        for offset in range(1, years + 1):
            year_spans.extend(
                (
                    start - relativedelta(years=offset),
                    stop - relativedelta(years=offset),
                )
                for start, stop in spans
            )
        return year_spans

    def _date_range_to_str(self, force_period=False):
        """Human readable span of the visible horizon."""
        self.ensure_one()
        ranges = self._get_date_range(force_period=force_period)
        if not ranges:
            return ''
        start = ranges[0][0]
        stop = ranges[-1][1]
        first = start.strftime('%d/%m/%Y')
        last = stop.strftime('%d/%m/%Y')
        return f'{first} - {last}'