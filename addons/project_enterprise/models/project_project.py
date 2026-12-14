# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models

from .action_context import action_context_values


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    def web_gantt_write(self, ids, changes):
        """Guarded commit of a project Gantt drag.

        Scheduling a previously undated project sends the whole pill payload;
        empty relational values in it would wipe the manager and the customer
        already stored on the record, so they are stripped before the write.
        """
        records = self.browse(ids).exists()
        cleaned = {}
        for name, value in (changes or {}).items():
            field = self._fields.get(name)
            if field and field.type in ('many2one', 'many2many') and not value:
                continue
            cleaned[name] = value
        return records.write(cleaned) if cleaned else True

    def action_view_tasks(self):
        """Open this project's tasks with the enterprise view switcher.

        - The Map mode disappears entirely for template projects and whenever
          the caller asks to hide the customer dimension.
        - Projects without milestones open the compact, milestone-free Map
          variant through the ``project_enterprise_map_compact`` context flag
          consumed by the Task Map controller (same popups as the dedicated
          ``project_task_map_view_no_title_no_milestone`` view).
        """
        self.ensure_one()
        action = self.env.ref(
            'project.act_project_project_2_project_task_all').read()[0]
        modes = [mode for mode in (action.get('view_mode') or '').split(',') if mode]
        for mode in ('gantt', 'map'):
            if mode not in modes:
                modes.append(mode)
        hide_map = bool(self.is_template) or bool(
            self.env.context.get('project_enterprise_hide_map_partner'))
        if hide_map and 'map' in modes:
            modes.remove('map')
        action['view_mode'] = ','.join(modes)
        # ``read()`` answers the window action's context and domain as literal
        # strings referencing ``active_id``; resolve both against ``self.id``
        # so popover clicks outside a project form never hit an unbound name.
        context = action_context_values(action, record_id=self.id, uid=self.env.uid)
        context['default_project_id'] = self.id
        context['active_id'] = self.id
        context['active_ids'] = [self.id]
        context['active_model'] = 'project.project'
        if 'map' in modes and not self.allow_milestones:
            context['project_enterprise_map_compact'] = True
        action['context'] = context
        if isinstance(action.get('domain'), str) and 'active_id' in action['domain']:
            action['domain'] = [
                ('project_id', '=', self.id),
                ('display_in_project', '=', True),
            ]
        return action

    @api.model
    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        """Capacity bars of the Project Gantt, grouped by project manager.

        ``value`` carries the hours of the planned tasks assigned to each
        manager that fall inside the visible period — prorated across the
        assignees of every task, exactly like the Task Gantt bars — while
        ``max_value`` holds the working hours the manager's calendar offers
        over the same window. The ``__default`` entry totals both columns so
        the total row can draw the aggregated capacity bar.
        """
        if group_field != 'user_id' or not record_ids:
            return {}
        bars = self._gantt_manager_bars(record_ids, period_start, period_stop)
        bars['__default'] = {
            'value': round(sum(bar['value'] for bar in bars.values()), 2),
            'max_value': round(sum(bar['max_value'] for bar in bars.values()), 2),
        }
        return bars

    def _gantt_manager_bars(self, record_ids, period_start, period_stop):
        """Per-manager workload versus availability over the visible period."""
        users = self.env['res.users'].browse(record_ids).exists()
        users = users.filtered(lambda user: not user.share)
        tasks = self.env['project.task'].search([
            ('user_ids', 'in', users.ids),
            ('planned_date_begin', '!=', False), ('date_deadline', '!=', False),
            ('planned_date_begin', '<', period_stop),
            ('date_deadline', '>', period_start),
        ])
        bars = {}
        for user in users:
            workload = 0.0
            for task in tasks.filtered(lambda task, u=user: u in task.user_ids):
                share = task.allocated_hours / max(len(task.user_ids), 1)
                workload += share * task._visible_share(
                    task, period_start, period_stop, user)
            capacity = user._gantt_manager_capacity(period_start, period_stop)
            bar = {'value': round(workload, 2), 'max_value': round(capacity, 2)}
            if bar['value'] > bar['max_value'] > 0:
                bar['warning'] = True
            bars[str(user.id)] = bar
        return bars

    def _get_task_map_popup_fields(self):
        """Popup keys of the Map view for this project (used by the controller)."""
        self.ensure_one()
        fields_to_show = ['address', 'customer', 'project', 'milestone', 'assignees', 'date']
        if self.env.context.get('project_enterprise_map_compact') or not self.allow_milestones:
            fields_to_show.remove('milestone')
        if self.env.context.get('project_enterprise_map_no_title'):
            fields_to_show.remove('project')
        return fields_to_show