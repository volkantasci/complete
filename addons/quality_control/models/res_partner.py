# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    quality_rate = fields.Float(string="Quality Rate (%)", compute="_calc_partner_quality_rate")
    quality_check_count = fields.Integer(
        string="Quality Check Count", compute="_calc_partner_quality_rate"
    )

    def _calc_partner_quality_rate(self):
        if not self.ids:
            for p in self:
                p.quality_rate = 0.0
                p.quality_check_count = 0
            return
        rows = self.env["quality.check"]._read_group(
            [
                ("partner_id", "in", self.ids),
                ("quality_state", "in", ("pass", "fail")),
            ],
            ["partner_id"],
            ["quality_rate:avg", "__count"],
        )
        stats_map = {partner.id: (avg_val or 0.0, cnt) for partner, avg_val, cnt in rows}
        for p in self:
            rate, cnt = stats_map.get(p.id, (0.0, 0))
            p.quality_rate = rate
            p.quality_check_count = cnt

    def action_see_quality_rate(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Quality Checks — %s", self.display_name),
            "res_model": "quality.check",
            "view_mode": "list,kanban,pivot,graph,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }
