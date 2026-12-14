# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    @api.readonly
    def get_gantt_data(self, *args, **kwargs):
        """Adds the managers' contract working periods to the answer (R7).

        The Project Gantt groups by project manager and shades the cells
        outside each manager's HR contract exactly like the Task Gantt shades
        its assignees; the intervals ride along under ``working_periods``,
        keyed by manager user ID.
        """
        result = super().get_gantt_data(*args, **kwargs)
        params = self.env['project.task']._gantt_call_params(args, kwargs)
        if 'user_id' in (params.get('groupby') or []):
            user_ids = self._tl_group_value_ids(result.get('groups'), 'user_id')
            result['working_periods'] = self.env['project.task']._get_gantt_working_periods(
                user_ids, params.get('start_date'), params.get('stop_date'))
        return result