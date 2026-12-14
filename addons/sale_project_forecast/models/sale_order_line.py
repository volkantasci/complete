# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _planning_slot_values(self) -> dict:
        """Attach the line's project and generated task to the shift (R15).

        The unscheduled remainder shift created on order confirmation
        carries the project derived from the line's generated task, the
        line's own generated project, or the parent order's project, plus
        the generated task itself, so the shift lands on the right project
        planning rows right away.
        """
        inherit_vals = super()._planning_slot_values()
        project = (
            self.task_id.project_id
            or self.project_id
            or self.order_id.project_id
        )
        if project:
            inherit_vals["project_id"] = project.id
        if self.task_id:
            inherit_vals["task_id"] = self.task_id.id
        return inherit_vals