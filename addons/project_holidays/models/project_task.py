# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Datetime


class ProjectTask(models.Model):
    _inherit = 'project.task'

    time_off_warning = fields.Char(
        string='Time Off Warning',
        compute='_compute_time_off_warning',
    )
    time_off_count = fields.Integer(
        string='Time Off',
        compute='_compute_time_off_warning',
    )

    @api.depends('user_ids', 'date_deadline', 'allocated_hours')
    def _compute_time_off_warning(self):
        for task in self:
            task.time_off_warning = False
            task.time_off_count = 0
        if not self.env['hr.leave'].has_access('read'):
            return
        Leave = self.env['hr.leave']
        for task in self:
            if not task.user_ids:
                continue
            employees = self.env['hr.employee'].sudo().with_context(active_test=False).search([
                ('user_id', 'in', task.user_ids.ids),
            ])
            if not employees:
                continue
            task.time_off_count = Leave.search_count([
                ('employee_id', 'in', employees.ids),
                ('state', 'in', ('confirm', 'validate1', 'validate')),
            ])
            now = Datetime.now()
            stop = task.date_deadline or (now + timedelta(days=30))
            if stop <= now:
                continue
            leaves = Leave.search([
                ('employee_id', 'in', employees.ids),
                ('state', 'in', ('confirm', 'validate1', 'validate')),
                ('date_from', '<=', stop),
                ('date_to', '>=', now),
            ])
            if leaves:
                task.time_off_warning = task._format_time_off_warning(leaves)

    def _format_time_off_warning(self, leaves):
        self.ensure_one()
        names = ', '.join(sorted(set(leaves.mapped('employee_id.name'))))
        return self.env._(
            '%(names)s on time off: %(count)s request(s) in the task period.',
            names=names,
            count=len(leaves),
        )

    def action_view_time_off(self):
        self.ensure_one()
        employees = self.env['hr.employee'].sudo().with_context(active_test=False).search([
            ('user_id', 'in', self.user_ids.ids),
        ])
        action = self.env['ir.actions.act_window']._for_xml_id('hr_holidays.hr_leave_action_my')
        action['domain'] = [
            ('employee_id', 'in', employees.ids),
            ('state', 'in', ('confirm', 'validate1', 'validate')),
        ]
        action['name'] = self.env._('Time Off')
        return action
