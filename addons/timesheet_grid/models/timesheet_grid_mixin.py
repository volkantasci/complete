# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class TimesheetGridMixin(models.AbstractModel):
    _name = "timesheet.grid.mixin"
    _description = "Timesheet Grid Planned vs Worked Hours Mixin"

    def get_allocated_hours_field(self):
        return "allocated_hours"

    def get_worked_hours_fields(self):
        return []

    def get_planned_and_worked_hours_domain(self):
        return [("id", "in", self.ids)]

    def get_planned_and_worked_hours(self):
        """Return {record_id: {'allocated_hours', 'uom', 'worked_hours'}} in company UoM."""
        if not self:
            return {}
        company = self.env.company
        uom_day = self.env.ref("uom.product_uom_day", raise_if_not_found=False)
        is_days = bool(uom_day and company.timesheet_encode_uom_id == uom_day)
        factor = (
            company.project_time_mode_id._compute_quantity(
                1.0, company.timesheet_encode_uom_id, round=False
            )
            if company.project_time_mode_id and company.timesheet_encode_uom_id
            else 1.0
        )
        alloc_field = self.get_allocated_hours_field()
        worked_fields = self.get_worked_hours_fields()
        records = self.search(self.get_planned_and_worked_hours_domain())
        result = {}
        for rec in records:
            allocated = float(rec[alloc_field] or 0.0) if alloc_field in rec._fields else 0.0
            worked = sum(float(rec[wf] or 0.0) for wf in worked_fields if wf in rec._fields)
            result[rec.id] = {
                "allocated_hours": round(allocated * factor, 4),
                "worked_hours": round(worked * factor, 4),
                "uom": "days" if is_days else "hours",
            }
        return result
