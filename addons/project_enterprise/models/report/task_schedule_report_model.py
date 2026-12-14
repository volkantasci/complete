# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ReportProjectTaskSchedule(models.AbstractModel):
    """Rendering context of the landscape task schedule PDF (``report_tasks``).

    The grid payload is built server-side by
    ``project.task.action_print_tasks`` and travels with the print action; this
    model only re-exposes it together with the printed records so the QWeb
    template can walk calendar bands without any client computation.
    """

    _name = 'report.project.task.schedule'
    _description = 'Task Schedule Report Model'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = dict(data or {})
        docs = self.env['project.task'].browse(docids).exists()
        return {
            **data,
            'doc_ids': docs.ids,
            'doc_model': 'project.task',
            'docs': docs,
            'grid': data.get('grid') or {'bands': [], 'columns': []},
            'scale': data.get('scale') or 'month',
            'range_label': data.get('range_label') or '',
        }