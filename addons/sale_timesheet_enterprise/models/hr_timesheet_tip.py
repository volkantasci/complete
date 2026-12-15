# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import random

from odoo import api, fields, models


class HrTimesheetTip(models.Model):  # tip model
    _name = "hr.timesheet.tip"
    _description = "Timesheets Leaderboard Tip"  # model label
    _order = "id asc"

    name = fields.Char(string="Tip", required=True, translate=True)

    @api.model
    def _get_random_tip(self):
        tips = self.search([])
        if not tips:
            return {"id": False, "name": ""}
        tip = random.choice(tips)  # noqa: S311
        return {"id": tip.id, "name": tip.name}
