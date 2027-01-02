# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    time_off_count = fields.Integer(
        string='Time Off',
        compute='_compute_time_off_count',
        help='Time off requests of the project team members (manager and task assignees).',
    )

    def _get_time_off_users(self):
        self.ensure_one()
        users = self.user_id
        users |= self.task_ids.user_ids
        return users.filtered(lambda user: not user.share)

    def _get_time_offs(self):
        """Time off of the project team members, approved and requested."""
        if not self:
            return self.env['hr.leave']
        if not self.env['hr.leave'].has_access('read'):
            return self.env['hr.leave']
        users = self.env['res.users']
        for project in self:
            users |= project._get_time_off_users()
        employees = self.env['hr.employee'].sudo().with_context(active_test=False).search([
            ('user_id', 'in', users.ids),
        ])
        return self.env['hr.leave'].search([
            ('employee_id', 'in', employees.ids),
            ('state', 'in', ('confirm', 'validate1', 'validate')),
        ])

    def _compute_time_off_count(self):
        if not self.env['hr.leave'].has_access('read'):
            for project in self:
                project.time_off_count = 0
            return
        Leave = self.env['hr.leave']
        for project in self:
            project.time_off_count = Leave.search_count(project._time_off_domain())

    def _time_off_domain(self):
        self.ensure_one()
        users = self._get_time_off_users()
        employees = self.env['hr.employee'].sudo().with_context(active_test=False).search([
            ('user_id', 'in', users.ids),
        ])
        return [
            ('employee_id', 'in', employees.ids),
            ('state', 'in', ('confirm', 'validate1', 'validate')),
        ]

    def action_view_time_off(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('hr_holidays.hr_leave_action_my')
        action['domain'] = self._time_off_domain()
        action['context'] = {'default_employee_id': self.user_id.employee_id.id or False}
        action['name'] = self.env._('Time Off')
        return action
