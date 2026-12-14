# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class IrActionsActWindow(models.Model):
    _inherit = 'ir.actions.act_window'

    # Task actions gaining both enterprise views.
    _PE_TASK_MODES = {
        'project.action_view_task': ('gantt', 'map'),
        'project.action_view_my_task': ('gantt', 'map'),
        'project.action_view_all_task': ('gantt', 'map'),
        'project.act_project_project_2_project_task_all': ('gantt', 'map'),
        'project.action_view_task_from_milestone': ('gantt', 'map'),
        'project.project_task_action_sub_task': ('gantt', 'map'),
        'project.project_task_action_from_partner': ('gantt', 'map'),
    }
    # Project actions gaining the timeline only.
    _PROJECT_MODES = {
        'project.open_view_project_all': ('gantt',),
        'project.open_view_project_all_config': ('gantt',),
        'project.open_view_project_all_group_stage': ('gantt',),
        'project.open_view_project_all_config_group_stage': ('gantt',),
        'project.project_sharing_project_task_action': ('gantt',),
    }

    @api.model
    def _project_enterprise_extend_view_modes(self):
        """Append the enterprise view modes to the Community task/project actions.

        Runs from an installation data ``<function>`` hook so the switcher of
        every pre-existing action offers Gantt (and Map for tasks) without any
        fragile cross-module record rewriting. Idempotent on upgrade.
        """
        groups = (
            [(xmlid, modes) for xmlid, modes in self._PE_TASK_MODES.items()]
            + [(xmlid, modes) for xmlid, modes in self._PROJECT_MODES.items()]
        )
        for xmlid, modes in groups:
            action = self.env.ref(xmlid, raise_if_not_found=False)
            if not action:
                continue
            current = [mode for mode in (action.view_mode or '').split(',') if mode]
            added = False
            for mode in modes:
                if mode not in current:
                    current.append(mode)
                    added = True
            if added:
                action.view_mode = ','.join(current)