# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    quality_rate = fields.Float(string="Quality Rate (%)", compute="_calc_partner_quality_rate")

    def _calc_partner_quality_rate(self):
        if not self.ids:
            for p in self:
                p.quality_rate = 0.0
            return
        rows = self.env["quality.check"]._read_group(
            [
                ("partner_id", "in", self.ids),
                ("quality_state", "in", ("pass", "fail")),
            ],
            ["partner_id"],
            ["quality_rate:avg"],
        )
        rate_map = {partner.id: avg_val or 0.0 for partner, avg_val in rows}
        for p in self:
            p.quality_rate = rate_map.get(p.id, 0.0)
