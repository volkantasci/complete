# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    def action_new_quotation(self):
        action = super().action_new_quotation()
        if self.partner_assigned_id:
            context = dict(action.get("context") or {})
            context["default_referrer_id"] = self.partner_assigned_id.id
            action["context"] = context
        return action
