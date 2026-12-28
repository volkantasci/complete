# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class FieldServicePlanningSend(models.TransientModel):
    _inherit = "planning.send"

    def action_send(self):
        draft_with_customer = self.slot_ids.filtered(
            lambda s: s.state == "1_draft" and s.partner_id
        )
        res = super(
            FieldServicePlanningSend,
            self.with_context(field_service_skip_confirmation=True),
        ).action_send()
        published = draft_with_customer.filtered(lambda s: s.state == "2_published")
        if published:
            published.sudo()._send_intervention_scheduled()
        return res
