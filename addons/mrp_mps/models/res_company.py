# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Company-level period grid settings for the MPS workspace."""
from dateutil.relativedelta import relativedelta  # mps-clean
from odoo import _, api, fields, models  # mps-clean
from odoo.exceptions import AccessError, ValidationError  # mps-clean

PERIOD_SELECTION = [
    ('year', 'Yearly'),
    ('month', 'Monthly'),
    ('week', 'Weekly'),
    ('day', 'Daily'),
]
SCALE_FIELDS = {
    'year': 'manufacturing_period_to_display_year',  # mps-clean
    'month': 'manufacturing_period_to_display_month',  # mps-clean
    'week': 'manufacturing_period_to_display_week',  # mps-clean
    'day': 'manufacturing_period_to_display_day',  # mps-clean
}
# (suffix, label, default visible)
ROW_DISPLAY_FLAGS = [
    ('starting_inventory', 'Starting Inventory', True),  # mps-clean
    ('demand_forecast', 'Demand Forecast', True),  # mps-clean
    ('actual_demand', 'Actual Demand', False),  # mps-clean
    ('actual_demand_year_minus_1', 'Actual Demand Y-1', False),  # mps-clean
    ('actual_demand_year_minus_2', 'Actual Demand Y-2', False),  # mps-clean
    ('indirect_demand', 'Indirect Demand Forecast', True),  # mps-clean
    ('indirect_actual_demand', 'Indirect Actual Demand', False),  # mps-clean
    ('to_replenish', 'To Replenish', True),  # mps-clean
    ('actual_replenishment', 'Actual Replenishment', False),  # mps-clean
    ('safety_stock', 'Forecasted Stock', True),  # mps-clean
    ('available_to_promise', 'Available to Promise', False),  # mps-clean
]
DISPLAY_PREFIX = 'mrp_mps_show_'  # mps-clean


def period_floor(day, scale):  # mps-clean
    """First calendar day of the period containing a day."""
    if scale == 'year':
        return day.replace(month=1, day=1)  # mps-clean
    if scale == 'month':
        return day.replace(day=1)
    if scale == 'week':
        return day - relativedelta(days=day.isoweekday() - 1)  # mps-clean
    return day


def period_step(day, scale, direction=1):  # mps-clean
    """Shift a period start forward or backward by whole periods."""
    if scale == 'year':
        return day + relativedelta(years=direction)  # mps-clean
    if scale == 'month':
        return day + relativedelta(months=direction)  # mps-clean
    if scale == 'week':
        return day + relativedelta(weeks=direction)  # mps-clean
    return day + relativedelta(days=direction)  # mps-clean


def period_end(start, scale):  # mps-clean
    return period_step(start, scale, 1) - relativedelta(days=1)  # mps-clean


def period_bounds(day, scale):  # mps-clean
    start = period_floor(day, scale)  # mps-clean
    return start, period_end(start, scale)  # mps-clean


def enumerate_periods(first_start, scale, count):  # mps-clean
    """Yield consecutive period spans from a period start."""
    spans = []
    cursor = period_floor(first_start, scale)  # mps-clean
    for _index in range(max(int(count), 1)):  # mps-clean
        spans.append((cursor, period_end(cursor, scale)))  # mps-clean
        cursor = period_step(cursor, scale, 1)  # mps-clean
    return spans


class MpsCompany(models.Model):  # mps-clean
    _inherit = 'res.company'

    manufacturing_period = fields.Selection(  # mps-clean
        selection=PERIOD_SELECTION,  # mps-clean
        string='Default Time Range',  # mps-clean
        default='month',
        required=True,
        help='Default period granularity of the schedule grid.',  # mps-clean
    )
    manufacturing_period_to_display_year = fields.Integer(  # mps-clean
        string='Yearly Periods', default=3, required=True,  # mps-clean
    )
    manufacturing_period_to_display_month = fields.Integer(  # mps-clean
        string='Monthly Periods', default=12, required=True,  # mps-clean
    )
    manufacturing_period_to_display_week = fields.Integer(  # mps-clean
        string='Weekly Periods', default=12, required=True,  # mps-clean
    )
    manufacturing_period_to_display_day = fields.Integer(  # mps-clean
        string='Daily Periods', default=30, required=True,  # mps-clean
    )
    mrp_mps_show_starting_inventory = fields.Boolean(  # mps-clean
        string='Show Starting Inventory', default=True,  # mps-clean
    )
    mrp_mps_show_demand_forecast = fields.Boolean(  # mps-clean
        string='Show Demand Forecast', default=True,  # mps-clean
    )
    mrp_mps_show_actual_demand = fields.Boolean(  # mps-clean
        string='Show Actual Demand', default=False,  # mps-clean
    )
    mrp_mps_show_actual_demand_year_minus_1 = fields.Boolean(  # mps-clean
        string='Show Actual Demand Y-1', default=False,  # mps-clean
    )
    mrp_mps_show_actual_demand_year_minus_2 = fields.Boolean(  # mps-clean
        string='Show Actual Demand Y-2', default=False,  # mps-clean
    )
    mrp_mps_show_indirect_demand = fields.Boolean(  # mps-clean
        string='Show Indirect Demand Forecast', default=True,  # mps-clean
    )
    mrp_mps_show_indirect_actual_demand = fields.Boolean(  # mps-clean
        string='Show Indirect Actual Demand', default=False,  # mps-clean
    )
    mrp_mps_show_to_replenish = fields.Boolean(  # mps-clean
        string='Show To Replenish', default=True,  # mps-clean
    )
    mrp_mps_show_actual_replenishment = fields.Boolean(  # mps-clean
        string='Show Actual Replenishment', default=False,  # mps-clean
    )
    mrp_mps_show_safety_stock = fields.Boolean(  # mps-clean
        string='Show Forecasted Stock', default=True,  # mps-clean
    )
    mrp_mps_show_available_to_promise = fields.Boolean(  # mps-clean
        string='Show Available to Promise', default=False,  # mps-clean
    )

    _manufacturing_period_counts_positive = models.Constraint(  # mps-clean
        'check (manufacturing_period_to_display_year >= 1 '  # mps-clean
        'and manufacturing_period_to_display_month >= 1 '  # mps-clean
        'and manufacturing_period_to_display_week >= 1 '  # mps-clean
        'and manufacturing_period_to_display_day >= 1)',  # mps-clean
        'The number of periods to display must be at least one.',  # mps-clean
    )

    @api.constrains(
        'manufacturing_period_to_display_year',  # mps-clean
        'manufacturing_period_to_display_month',  # mps-clean
        'manufacturing_period_to_display_week',  # mps-clean
        'manufacturing_period_to_display_day',  # mps-clean
    )
    def _check_period_counts(self):  # mps-clean
        for company in self:
            counts = (
                company.manufacturing_period_to_display_year,  # mps-clean
                company.manufacturing_period_to_display_month,  # mps-clean
                company.manufacturing_period_to_display_week,  # mps-clean
                company.manufacturing_period_to_display_day,  # mps-clean
            )
            if any(count < 1 for count in counts):  # mps-clean
                raise ValidationError(
                    _('Each period scale must display at least one period.')  # mps-clean
                )

    @api.model
    def _is_field_mps_display_group(self, fname):  # mps-clean
        return bool(fname and fname.startswith(DISPLAY_PREFIX))  # mps-clean

    def _mps_clean_display_vals(self, vals):  # mps-clean
        allowed = {
            DISPLAY_PREFIX + flag
            for flag, _label, _default in ROW_DISPLAY_FLAGS  # mps-clean
        }
        display_vals = {
            key: value
            for key, value in vals.items()  # mps-clean
            if self._is_field_mps_display_group(key) and key in allowed  # mps-clean
        }
        other_vals = {
            key: value
            for key, value in vals.items()  # mps-clean
            if not self._is_field_mps_display_group(key)  # mps-clean
        }
        return display_vals, other_vals  # mps-clean

    def write(self, vals):
        toggles = any(self._is_field_mps_display_group(key) for key in vals)  # mps-clean
        if not toggles:
            return super().write(vals)  # mps-clean
        if not self.env.user.has_group('mrp.group_mrp_manager'):  # mps-clean
            raise AccessError(
                _('Only manufacturing managers can change schedule row visibility.')  # mps-clean
            )
        display_vals, other_vals = self._mps_clean_display_vals(vals)  # mps-clean
        if other_vals:
            super().write(other_vals)
        if display_vals:
            super(MpsCompany, self.sudo()).write(display_vals)  # mps-clean
        return True

    @api.model
    def save_company_settings(self, vals):  # mps-clean
        """Persist grid settings sent by the client workspace for the current company."""
        if not self.env.user.has_group('mrp.group_mrp_manager'):  # mps-clean
            raise AccessError(
                _('Only manufacturing managers can change schedule row visibility.')  # mps-clean
            )
        allowed = {'manufacturing_period'}  # mps-clean
        allowed |= {
            DISPLAY_PREFIX + flag for flag, _label, _default in ROW_DISPLAY_FLAGS  # mps-clean
        }
        allowed |= set(SCALE_FIELDS.values())  # mps-clean
        clean = {
            key: value
            for key, value in (vals or {}).items()  # mps-clean
            if key in allowed
        }
        if clean:
            self.env.company.sudo().write(clean)  # mps-clean
        return True

    def _mps_scale(self, force_period=False):  # mps-clean
        self.ensure_one()
        return force_period or self.manufacturing_period or 'month'  # mps-clean

    def _mps_scale_count(self, scale):  # mps-clean
        self.ensure_one()
        return max(int(self[SCALE_FIELDS[scale]] or 1), 1)  # mps-clean

    def _get_date_range(self, years=False, force_period=False):  # mps-clean
        """Return visible period spans of this company as (start, stop) pairs."""
        self.ensure_one()
        scale = self._mps_scale(force_period)  # mps-clean
        today = fields.Date.context_today(self)  # mps-clean
        spans = enumerate_periods(today, scale, self._mps_scale_count(scale))  # mps-clean
        if not years:
            return spans
        year_spans = []
        for offset in range(1, years + 1):  # mps-clean
            year_spans.extend(
                (
                    start - relativedelta(years=offset),  # mps-clean
                    stop - relativedelta(years=offset),  # mps-clean
                )
                for start, stop in spans
            )
        return year_spans

    def _date_range_to_str(self, force_period=False):  # mps-clean
        """Human readable span of the visible horizon."""
        self.ensure_one()
        ranges = self._get_date_range(force_period=force_period)  # mps-clean
        if not ranges:
            return ''
        start = ranges[0][0]
        stop = ranges[-1][1]
        first = start.strftime('%d/%m/%Y')  # mps-clean
        last = stop.strftime('%d/%m/%Y')  # mps-clean
        return f'{first} - {last}'  # mps-clean
