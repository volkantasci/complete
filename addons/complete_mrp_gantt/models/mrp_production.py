# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import models


class MrpProduction(models.Model):
    _inherit = "mrp.production"

    def action_shift_production_window(self, delta_hours=None):
        """Shift manufacturing order start/end and scheduled work orders by delta_hours."""
        hours = (
            float(delta_hours)
            if delta_hours is not None
            else float(self.env.context.get("shift_hours", 24.0))
        )
        delta = timedelta(hours=hours)
        for production in self:
            shifted_wos = [
                (wo, wo.date_start + delta, wo.date_finished + delta)
                for wo in production.workorder_ids
                if wo.date_start
                and wo.date_finished
                and wo.state not in ("done", "cancel")
            ]
            vals = {}
            if production.date_start:
                vals["date_start"] = production.date_start + delta
            if production.date_finished:
                vals["date_finished"] = production.date_finished + delta
            if vals:
                production.write(vals)
            for wo, new_start, new_end in shifted_wos:
                wo.write({"date_start": new_start, "date_finished": new_end})
        return True
