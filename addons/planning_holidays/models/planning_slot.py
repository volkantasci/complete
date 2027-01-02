# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.fields import Datetime

# Leave states that reserve an employee's time: approved ones have a resource
# calendar leave, pending ones only an hr.leave request.
APPROVED_STATES = ('validate', 'validate1')
PENDING_STATES = ('confirm',)


def _to_utc_naive(value):
    if isinstance(value, str):
        value = Datetime.to_datetime(value)
    if value.tzinfo is None:
        return value
    return value.astimezone(ZoneInfo('UTC')).replace(tzinfo=None)


class PlanningSlot(models.Model):
    _inherit = 'planning.slot'

    on_time_off = fields.Selection(
        selection=[('approved', 'On Time Off'), ('requested', 'Time Off Requested')],
        string='On Time Off',
        compute='_compute_time_off_array',
        search='_search_on_time_off',
        help='Approved or requested time off (or a public holiday) overlapping this shift.',
    )
    time_off_warning = fields.Char(
        string='Time Off Warning',
        compute='_compute_time_off_array',
        help='Warning listing the time off of the assigned people during this shift.',
    )

    def _search_on_time_off(self, operator, value):
        """Search the shifts per time off state: false = none, approved, requested.

        Odoo normalizes ``!=`` into ``not in`` and ``=`` into ``in`` for the
        searchable field, so the set operators are handled with their collection
        of values.
        """
        if operator in ('in', 'not in', 'any', 'not any'):
            try:
                values = list(value)
            except TypeError:
                values = [value]
            negated = operator in ('not in', 'not any')
        elif operator in ('=', '!='):
            values = [value]
            negated = operator == '!='
        else:
            return [('id', 'in', [])]
        values = [v for v in values if v in (False, None, 'approved', 'requested')]
        if not values:
            return [('id', 'in', [])]
        leaves = self.env['hr.leave'].sudo().search([
            ('state', 'in', APPROVED_STATES + PENDING_STATES),
        ])
        holidays = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('holiday_id', '=', False),
        ])
        if leaves:
            candidate_domain = [
                ('resource_ids', 'in', leaves.employee_id.resource_id.ids),
                ('start_datetime', '<', max(leaves.mapped('date_to'))),
                ('end_datetime', '>', min(leaves.mapped('date_from'))),
            ]
        elif holidays:
            candidate_domain = [
                ('start_datetime', '<', max(holidays.mapped('date_to'))),
                ('end_datetime', '>', min(holidays.mapped('date_from'))),
            ]
        else:
            candidate_domain = [('id', '!=', False)]
        slots = self.sudo().search(candidate_domain)
        matched = []
        for value in values:
            if value in (False, None):
                matched.extend(slot.id for slot in slots if not slot.on_time_off)
            else:
                matched.extend(slot.id for slot in slots if slot.on_time_off == value)
        matched = sorted(set(matched))
        if negated:
            return [('id', 'not in', matched)]
        return [('id', 'in', matched)]
    @api.depends('resource_ids', 'start_datetime', 'end_datetime')
    def _compute_time_off_array(self):
        for slot in self:
            slot.on_time_off = False
            slot.time_off_warning = False
        if not self:
            return
        leaves = self.env['hr.leave'].sudo().search([
            ('state', 'in', APPROVED_STATES + PENDING_STATES),
            ('date_from', '<=', max(self.mapped('end_datetime'))),
            ('date_to', '>=', min(self.mapped('start_datetime'))),
        ])
        holidays = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('holiday_id', '=', False),
            ('date_from', '<=', max(self.mapped('end_datetime'))),
            ('date_to', '>=', min(self.mapped('start_datetime'))),
        ])
        leaves_by_employee = {}
        for leave in leaves:
            leaves_by_employee.setdefault(leave.employee_id.id, []).append(leave)
        for slot in self:
            if not slot.start_datetime or not slot.end_datetime:
                continue
            if holidays:
                slot.on_time_off = 'approved'
            warning_parts = []
            employees = slot.employee_ids
            for employee in employees:
                for leave in leaves_by_employee.get(employee.id, []):
                    if leave.date_from < slot.end_datetime and leave.date_to > slot.start_datetime:
                        slot.on_time_off = (
                            'approved' if leave.state in APPROVED_STATES else 'requested'
                        )
                        warning_parts.append(slot._time_off_warning_sentence(employee, leave))
            if warning_parts:
                slot.time_off_warning = ' '.join(warning_parts)

    def _time_off_warning_sentence(self, employee, leave):
        self.ensure_one()
        leave_type = leave.work_entry_type_id.name or self.env._('Time Off')
        start = self._format_time_off_bound(leave.date_from)
        end = self._format_time_off_bound(leave.date_to)
        pending = leave.state in PENDING_STATES
        text = self.env._(
            '%(name)s has time off during this shift: %(leave_type)s from %(start)s to %(end)s.',
            name=employee.name,
            leave_type=leave_type,
            start=start,
            end=end,
        )
        if pending:
            text = self.env._(
                '%(name)s has time off during this shift: %(leave_type)s'
                ' from %(start)s to %(end)s (not yet approved).',
                name=employee.name,
                leave_type=leave_type,
                start=start,
                end=end,
            )
        return text

    def _format_time_off_bound(self, value):
        tz = ZoneInfo(self.env.user.tz or 'UTC')
        local = value.replace(tzinfo=ZoneInfo('UTC')).astimezone(tz)
        return local.strftime('%Y-%m-%d %H:%M')

    @api.model
    def _time_offs_for_resources(self, resource_ids, start_datetime, stop_datetime):
        """Time off entries per resource for the planning schedule window.

        Returns ``{str(resource_id): [{start, stop, state, name, type}, ...]}``.
        Approved leaves come from ``hr.leave`` (state validate/validate1); requested
        ones (state confirm) are flagged so the schedule can hatch them separately.
        Company public holidays (calendar leaves without resource or holiday) are
        added to every resource of the company with ``state='holiday'``.
        """
        if not resource_ids or not start_datetime or not stop_datetime:
            return {}
        start = _to_utc_naive(start_datetime)
        stop = _to_utc_naive(stop_datetime)
        resources = self.env['resource.resource'].sudo().browse(resource_ids).exists()
        employees = resources.mapped('employee_id')
        if not employees:
            return {}
        leaves = self.env['hr.leave'].sudo().search([
            ('employee_id', 'in', employees.ids),
            ('state', 'in', APPROVED_STATES + PENDING_STATES),
            ('date_from', '<=', stop),
            ('date_to', '>=', start),
        ])
        by_employee = {}
        for leave in leaves:
            by_employee.setdefault(leave.employee_id.id, []).append(leave)
        holidays = self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('holiday_id', '=', False),
            ('date_from', '<=', stop),
            ('date_to', '>=', start),
        ])
        result = {}
        seen = set()
        for resource in resources:
            emp = resource.employee_id
            entries = []
            for leave in by_employee.get(emp.id, []):
                entries.append({
                    'start': fields.Datetime.to_string(leave.date_from),
                    'stop': fields.Datetime.to_string(leave.date_to),
                    'state': 'approved' if leave.state in APPROVED_STATES else 'requested',
                    'name': leave.display_name or '',
                    'type': leave.work_entry_type_id.name or self.env._('Time Off'),
                })
            for holiday in holidays:
                key = (resource.id, holiday.id)
                if key in seen:
                    continue
                seen.add(key)
                entries.append({
                    'start': fields.Datetime.to_string(holiday.date_from),
                    'stop': fields.Datetime.to_string(holiday.date_to),
                    'state': 'holiday',
                    'name': holiday.name or '',
                    'type': self.env._('Public holiday'),
                })
            if entries:
                result[str(resource.id)] = entries
        return result

    @api.model
    @api.readonly
    def get_gantt_data(
        self, domain, groupby, read_specification, limit=None, offset=0,
        unavailability_fields=None, progress_bar_fields=None, start_date=None,
        stop_date=None, scale=None,
    ):
        res = super().get_gantt_data(
            domain, groupby, read_specification, limit=limit, offset=offset,
            unavailability_fields=unavailability_fields,
            progress_bar_fields=progress_bar_fields, start_date=start_date,
            stop_date=stop_date, scale=scale,
        )
        res_ids = self._tl_group_value_ids(res.get('groups', []), 'resource_ids')
        res['time_offs'] = self._time_offs_for_resources(res_ids, start_date, stop_date)
        return res
