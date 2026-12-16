# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import models as odoo_models


class AttendanceTimeRule(odoo_models.Model):
    _inherit = "hr.time.rule"

    def _get_output_attendance_vals(self, *args, **kwargs):
        """Propagate premium pay categories onto generated attendance intervals."""
        vals = super()._get_output_attendance_vals(*args, **kwargs)
        categories = self.premium_pay_category_ids
        if not categories:
            return vals
        commands = [
            Command.link(category.id) for category in categories
        ]
        if isinstance(vals, dict):
            vals["category_options_ids"] = commands
        elif isinstance(vals, list):
            for item in vals:
                if isinstance(item, dict):
                    item.setdefault("category_options_ids", commands)
        return vals
