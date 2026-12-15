# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class FieldServiceStockReport(models.AbstractModel):
    _inherit = "report.planning_field_service.worksheet_custom"

    @api.model
    def _get_report_extra_sections(self, slot, values):
        extra = dict(super()._get_report_extra_sections(slot, values) or {})
        if hasattr(slot, "_get_report_equipment_rows"):
            extra["equipment_lines"] = slot._get_report_equipment_rows()
        return extra
