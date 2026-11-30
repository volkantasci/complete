# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class ResGroups(models.Model):
    _inherit = "res.groups"

    @api.model
    def _get_light_group_xmlids(self):
        return [
            *super()._get_light_group_xmlids(),
            "timesheet_grid.group_timesheet_assistant",
        ]
