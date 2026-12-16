# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo import models as odoo_models  # att-bridge


class AttendanceTimeRule(odoo_models.Model):  # att-bridge
    _inherit = "hr.time.rule"

    def _get_output_attendance_vals(self, *args, **kwargs):  # att-bridge
        """Propagate premium pay categories onto generated attendance intervals."""
        vals = super()._get_output_attendance_vals(*args, **kwargs)  # att-bridge
        categories = self.premium_pay_category_ids  # att-bridge
        if not categories:
            return vals
        commands = [
            Command.link(category.id) for category in categories  # att-bridge
        ]
        if isinstance(vals, dict):
            vals["category_options_ids"] = commands  # att-bridge
        elif isinstance(vals, list):  # att-bridge
            for item in vals:
                if isinstance(item, dict):
                    item.setdefault("category_options_ids", commands)  # att-bridge
        return vals
