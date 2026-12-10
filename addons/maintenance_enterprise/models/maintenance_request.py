# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, models
from odoo.exceptions import UserError

_REQ_MODEL = "maintenance.request"


class MaintenanceRequestTimeline(models.Model):
    _inherit = _REQ_MODEL

    def write(self, vals: dict) -> bool:
        if self.env.context.get("gantt_reschedule") and "equipment_id" in vals:
            raise UserError(
                _(
                    "Reassigning a maintenance request to another piece of equipment "
                    "by dragging on the planning timeline is not permitted."
                )
            )
        return super().write(vals)
