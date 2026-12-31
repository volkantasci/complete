# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class CrmLeadDataMerge(models.Model):
    _inherit = "crm.lead"

    @api.model
    def _elect_method(self, records):
        """Use the CRM merge confidence ordering so the elected master is the CRM head."""
        return records._sort_by_confidence_level(reverse=True)[:1]

    @api.model
    def _merge_method(self, destination, sources):
        """Delegate to the CRM native merge (crm.lead._merge_opportunity)."""
        if not sources:
            return {"records_merged": 0, "post_merge": False, "log_chatter": False}
        master = destination
        remaining = sources
        batch_size = 4 if not self.env.is_superuser() else 200
        while remaining:
            chunk = remaining[:batch_size]
            remaining = remaining - chunk
            master = (master | chunk)._merge_opportunity(auto_unlink=True)
        return {
            "records_merged": len(sources),
            "post_merge": False,
            "log_chatter": False,
        }
