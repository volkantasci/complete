# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools


class ReportProjectTaskUser(models.Model):
    _inherit = 'report.project.task.user'

    planned_date_begin = fields.Datetime(
        string='Planned Start', readonly=True,
        help='Planned start timestamp of the task, as stored on the task record.',
    )

    @staticmethod
    def _pe_inject_column(sql_obj, anchor, column):
        """Inject ``column`` after ``anchor`` inside a composed SQL term."""
        code, params, to_flush = sql_obj._sql_tuple
        injected = code.replace(anchor, anchor + '\n                ' + column, 1)
        return tools.SQL(injected, *params, to_flush=to_flush)

    def _select(self):
        # expose the planned start next to the other task columns of the view
        return self._pe_inject_column(
            super()._select(), 't.id as task_id,', 't.planned_date_begin,')

    def _group_by(self):
        return self._pe_inject_column(
            super()._group_by(), 't.id,', 't.planned_date_begin,')