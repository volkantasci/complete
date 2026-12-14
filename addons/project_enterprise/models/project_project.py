# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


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
        context = dict(action.get('context') or {})
        context['default_project_id'] = self.id
        if 'map' in modes and not self.allow_milestones:
            context['project_enterprise_map_compact'] = True
        action['context'] = context
        return action

    def _get_task_map_popup_fields(self):
        """Popup keys of the Map view for this project (used by the controller)."""
        self.ensure_one()
        fields_to_show = ['address', 'customer', 'project', 'milestone', 'assignees', 'date']
        if self.env.context.get('project_enterprise_map_compact') or not self.allow_milestones:
            fields_to_show.remove('milestone')
        if self.env.context.get('project_enterprise_map_no_title'):
            fields_to_show.remove('project')
        return fields_to_show