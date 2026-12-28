# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models
from odoo.tools import html2plaintext


class FieldServiceInterventionReport(models.AbstractModel):
    _name = "report.planning_field_service.worksheet_custom"
    _description = "Field Service Intervention Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        data = dict(data or {})
        self.env["planning.slot"].browse(docids).check_access("read")
        slots = self.env["planning.slot"].sudo().browse(docids).exists()
        report_group = self.env.ref(
            "planning.group_field_service_hide_price", raise_if_not_found=False
        )
        hide_prices = bool(
            report_group
            and (
                report_group.sudo() in self.env.user.sudo().group_ids
                or report_group.sudo() in self.env.ref("base.group_user").sudo().implied_ids
            )
        )
        docs = []
        for slot in slots:
            technician_names = (
                ", ".join(
                    slot.resource_ids.filtered(lambda r: r.resource_type == "user").mapped("name")
                )
                or slot.resource_ids.mapped("name")
                and ", ".join(slot.resource_ids.mapped("name"))
                or ""
            )
            values = {
                "slot": slot,
                "partner": slot.partner_id,
                "technician_names": technician_names,
                "report_date": slot.end_datetime or slot.start_datetime,
                "note": html2plaintext(slot.name or ""),
                "hide_prices": hide_prices,
                "can_show_prices": not hide_prices,
                "company": slot.company_id or self.env.company,
            }
            values["extra_sections"] = self._get_report_extra_sections(slot, values)
            docs.append(values)
        return {
            "doc_ids": slots.ids,
            "doc_model": "planning.slot",
            "docs": docs,
            "hide_prices": hide_prices,
        }

    @api.model
    def _get_report_extra_sections(self, slot, values):
        """Hook extended by the bridge modules (worksheet, stock, sale_timesheet)."""
        return {}
