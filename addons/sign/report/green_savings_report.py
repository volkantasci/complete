# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class GreenSavingsReport(models.AbstractModel):
    _name = "report.sign.green_savings_report"
    _description = "Sign Green Savings Environmental Impact Report"

    @api.model
    def _compute_metrics(self):
        """Compute sheets, paper mass, water, wood, CO2, waste, and energy saved (R11)."""
        reqs = self.env["sign.request"].sudo().search([("state", "in", ("sent", "signed"))])
        total_sheets = 0
        sent_count = 0
        signed_count = 0
        for req in reqs:
            pages = sum(req.template_id.document_ids.mapped("num_pages")) or 1
            signers = len(req.request_item_ids)
            if req.state == "signed":
                signed_count += 1
                total_sheets += pages * (signers + len(req.cc_partner_ids))
            else:
                sent_count += 1
                total_sheets += pages * signers

        paper_kg = total_sheets * 0.005 * 0.9
        water_l = paper_kg * 88.578
        wood_kg = paper_kg * 3.62
        co2_kg = paper_kg * 8.482
        waste_kg = paper_kg * 0.585
        energy_kwh = paper_kg * 7.913

        metrics = {
            "sent_count": sent_count,
            "signed_count": signed_count,
            "sheets": total_sheets,
            "paper_kg": round(paper_kg, 2),
            "water_l": round(water_l, 1),
            "showers": round(water_l / 65.0, 1),
            "wood_kg": round(wood_kg, 2),
            "trees": round(wood_kg * 12.0 / 1000.0, 3),
            "co2_kg": round(co2_kg, 2),
            "fuel_l": round(co2_kg / 8.9, 2),
            "waste_kg": round(waste_kg, 2),
            "cans": int(round(waste_kg * 1000.0 / 15.0)),
            "energy_kwh": round(energy_kwh, 2),
            "computer_hours": round(energy_kwh / 0.75, 1),
        }
        metrics["cards"] = [
            {
                "title": "Paper Savings",
                "headline": f"{metrics['sheets']} sheets",
                "sub": f"{metrics['paper_kg']} kg paper saved",
                "tone": "text-success",
            },
            {
                "title": "Water",
                "headline": f"{metrics['water_l']} L",
                "sub": f"≈ {metrics['showers']} showers",
                "tone": "text-primary",
            },
            {
                "title": "Wood",
                "headline": f"{metrics['wood_kg']} kg",
                "sub": f"≈ {metrics['trees']} trees",
                "tone": "text-success",
            },
            {
                "title": "Carbon Emissions",
                "headline": f"{metrics['co2_kg']} kg CO₂",
                "sub": f"≈ {metrics['fuel_l']} L fuel",
                "tone": "text-info",
            },
            {
                "title": "Waste",
                "headline": f"{metrics['waste_kg']} kg",
                "sub": f"≈ {metrics['cans']} aluminum cans",
                "tone": "text-warning",
            },
            {
                "title": "Energy",
                "headline": f"{metrics['energy_kwh']} kWh",
                "sub": f"≈ {metrics['computer_hours']} computer hours",
                "tone": "text-danger",
            },
        ]
        return metrics

    @api.model
    def _get_report_values(self, docids, data=None):
        return {
            "doc_ids": docids,
            "doc_model": "sign.request",
            "metrics": self._compute_metrics(),
        }
