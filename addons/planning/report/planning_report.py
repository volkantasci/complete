# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, models
from odoo.exceptions import UserError


class ReportPlanningSlot(models.AbstractModel):
    _name = "report.planning.slot_report"
    _description = "Planning Schedule PDF Grid Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data or not data.get("weeks"):
            raise UserError(
                _(
                    "Print the Planning schedule using the Print button in Gantt or Calendar "
                    "views so the visible period and row layout are included."
                )
            )
        return {
            "doc_ids": docids or [],
            "doc_model": "planning.slot",
            "weeks": data.get("weeks", []),
            "company": self.env.company,
            "report_title": data.get("title") or _("Planning Schedule"),
        }
