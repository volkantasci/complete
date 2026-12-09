# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


def _format_signed_number(value, force_plus=True, max_decimals=4):
    """Format a quantity or duration delta cleanly without redundant trailing zeros."""
    rounded = round(float(value or 0.0), max_decimals)
    if rounded == 0.0:
        return "0"
    formatted = f"{rounded:.{max_decimals}f}".rstrip("0").rstrip(".")
    if rounded > 0 and force_plus:
        return f"+{formatted}"
    return formatted


class ReportMrpPlmEcoChanges(models.AbstractModel):
    _name = "report.mrp_plm.eco_changes"
    _description = "ECO Changes Summary Report"

    @api.model
    def _get_report_values(self, docids, data=None):
        ecos = self.env["mrp.eco"].browse(docids)
        has_any_description = any(
            bool(entry.description)
            for eco in ecos
            for entry in (
                list(eco.bom_change_ids_on_line)
                + list(eco.bom_change_ids_on_byproduct)
                + list(eco.routing_change_ids)
            )
        )
        return {
            "doc_ids": docids,
            "doc_model": "mrp.eco",
            "docs": ecos,
            "display_description": has_any_description,
            "show_uom": self.env.user.has_group("uom.group_uom"),
            "fmt_delta": _format_signed_number,
        }
