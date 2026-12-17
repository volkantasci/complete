# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class LaborWorkcenterProductivity(models.Model):
    _inherit = 'mrp.workcenter.productivity'

    def _prepare_analytic_line_values(
        self, account_field_values, amount, unit_amount
    ):
        self.ensure_one()
        workorder = self.workorder_id
        if not workorder:
            parent = super()
            return parent._prepare_analytic_line_values(
                account_field_values, amount, unit_amount
            )
        values = workorder._prepare_analytic_line_values(
            account_field_values,
            amount,
            unit_amount,
        )
        label_parts = (
            f"[EMPL] {workorder.display_name} - ",
            f"{self.employee_id.display_name or ''}",
        )
        values.update({
            'name': ''.join(label_parts),
            'employee_id': self.employee_id.id,
        })
        return values
