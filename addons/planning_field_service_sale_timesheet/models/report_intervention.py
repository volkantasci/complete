# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class FieldServiceBillingReport(models.AbstractModel):
    _inherit = "report.planning_field_service.worksheet_custom"

    @api.model
    def _get_report_extra_sections(self, slot, values):
        extra = dict(super()._get_report_extra_sections(slot, values) or {})
        sale_lines = []
        if hasattr(slot, "_get_fsm_material_lines"):
            for line in slot._get_fsm_material_lines():
                sale_lines.append(
                    {
                        "name": line.product_id.display_name,
                        "quantity": line.product_uom_qty,
                        "price_unit": line.price_unit,
                        "subtotal": line.price_subtotal,
                    }
                )
        if sale_lines:
            extra["sale_lines"] = sale_lines
        timesheet_lines = []
        if hasattr(slot, "intervention_timesheet_ids"):
            for line in slot.sudo().intervention_timesheet_ids:
                timesheet_lines.append(
                    {
                        "date": line.date,
                        "employee": line.employee_id.name or "",
                        "name": line.name or "",
                        "unit_amount": line.unit_amount,
                    }
                )
        if timesheet_lines:
            extra["timesheet_lines"] = timesheet_lines
        return extra
