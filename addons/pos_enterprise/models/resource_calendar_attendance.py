# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ResourceCalendarAttendance(models.Model):
    _inherit = 'resource.calendar.attendance'

    @api.model
    def _load_pos_preparation_data_fields(self):  # pdis
        return ['id', 'dayofweek', 'hour_from', 'hour_to', 'day_period']

    @api.model
    def _load_pos_preparation_data_domain(self, data):  # pdis
        presets = data.get('pos.preset')
        if not presets:
            return []
        return [('calendar_id', 'in', presets.resource_calendar_id.ids)]
