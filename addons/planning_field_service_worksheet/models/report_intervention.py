# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class FieldServiceWorksheetReport(models.AbstractModel):
    _inherit = "report.planning_field_service.worksheet_custom"

    @api.model
    def _get_report_extra_sections(self, slot, values):
        extra = dict(super()._get_report_extra_sections(slot, values) or {})
        if hasattr(slot, "_get_props_formatted") and slot.worksheet_template_id:
            extra["worksheet_props"] = slot._get_props_formatted()
        if hasattr(slot, "_get_report_photo_data"):
            extra["photos"] = slot._get_report_photo_data()
        return extra
