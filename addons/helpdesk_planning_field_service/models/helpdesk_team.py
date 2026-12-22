# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class HelpdeskTeamFsm(models.Model):
    _inherit = "helpdesk.team"

    def _mail_get_message_subtypes(self):
        available_subtypes = super()._mail_get_message_subtypes()
        if not self.filtered("use_fsm"):
            subtype = self.env.ref(
                "helpdesk_planning_field_service.mt_ticket_intervention_completed",
                raise_if_not_found=False,
            )
            if subtype:
                available_subtypes -= subtype
        return available_subtypes
