# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

# Parameter names of the shared ``get_gantt_data`` contract, in positional order.
_GANTT_DATA_PARAMS = (
    'domain', 'groupby', 'read_specification', 'limit', 'offset',
    'unavailability_fields', 'progress_bar_fields', 'start_date', 'stop_date',
    'scale',
)


class ProjectTask(models.Model):
    _inherit = 'project.task'

    @api.model
    @api.readonly
    def get_gantt_data(self, *args, **kwargs):
        """Adds the assignees' contract working periods to the answer (R7).

        When the view groups by assignee, the Task Gantt shades the cells
        falling outside each employee's HR contract with the day-off grey; the
        intervals travel under ``working_periods``, keyed by user ID.
        """
        result = super().get_gantt_data(*args, **kwargs)
        params = self._gantt_call_params(args, kwargs)
        if 'user_ids' in (params.get('groupby') or []):
            user_ids = self._tl_group_value_ids(result.get('groups'), 'user_ids')
            result['working_periods'] = self._get_gantt_working_periods(
                user_ids, params.get('start_date'), params.get('stop_date'))
        return result

    @api.model
    def _gantt_call_params(self, args, kwargs):
        """Named view of a ``get_gantt_data`` call, positional arguments included."""
        params = dict(zip(_GANTT_DATA_PARAMS, args, strict=False))
        params.update(kwargs)
        return params

    @api.model
    def _get_gantt_working_periods(self, user_ids, start_date, stop_date):
        """Contract working periods per user inside ``[start_date, stop_date]``.

        Returns ``{str(user_id): [[start, stop], ...]}`` with the datetimes as
        strings and ``stop`` ``False`` for open-ended contracts, so the client
        can shade every cell the contracts do not cover. Employees are loaded
        archived-inclusive: a past contract keeps shading past periods, and an
        archived employee still binds its user. Users without an employee
        record — or when HR is not readable at all — get no entry, and the
        renderer leaves their rows unshaded.
        """
        if not user_ids or not start_date or not stop_date:
            return {}
        users = self.env['res.users'].browse(user_ids).exists()
        users = users.filtered(lambda user: not user.share)
        Employee = self.env['hr.employee']
        if not users or not Employee.has_access('read'):
            return {}
        employees = Employee.with_context(active_test=False).search([
            ('user_id', 'in', users.ids),
        ])
        periods = employees._get_working_periods_by_field(
            start_date, stop_date, 'user_id')
        return {
            str(user_id): [
                [self._working_period_bound(entry['start']),
                 self._working_period_bound(entry['end'])]
                for entry in entries
            ]
            for user_id, entries in periods.items()
        }

    @staticmethod
    def _working_period_bound(value):
        """A contract bound as a datetime string, or ``False`` when open-ended.

        The HR helper answers contract bounds as strings and the bounds of
        contract-less employees as datetimes; both travel as strings here.
        """
        if not value:
            return False
        return fields.Datetime.to_string(fields.Datetime.from_string(value))