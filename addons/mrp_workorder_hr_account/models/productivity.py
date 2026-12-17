# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class MrpWorkcenterProductivity(models.Model):
    _inherit = "mrp.workcenter.productivity"

    def _prepare_analytic_line_values(self, account_field_values, amount, unit_amount):
        self.ensure_one()
        if not self.workorder_id:
            return super()._prepare_analytic_line_values(account_field_values, amount, unit_amount)
        values = self.workorder_id._prepare_analytic_line_values(
            account_field_values, amount, unit_amount,
        )
        values.update({
            "name": (
                f"[EMPL] {self.workorder_id.display_name} - "
                f"{self.employee_id.display_name or ''}"
            ),
            "employee_id": self.employee_id.id,
        })
        return values
