# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class ProjectTaskRecurrence(models.Model):
    _inherit = 'project.task.recurrence'

    def _get_recurring_fields_to_postpone(self):
        """Postpone the planned start together with the other schedule fields."""
        return super()._get_recurring_fields_to_postpone() + ['planned_date_begin']