# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import models


class CalendarEvent(models.Model):
    _inherit = "calendar.event"

    def _appointment_crm_build_opportunity(self):
        lead = super()._appointment_crm_build_opportunity()
        if not lead:
            return lead
        vals = {}
        if self.appointment_website_id:
            vals["appointment_website_id"] = self.appointment_website_id.id
        if self.appointment_source_id:
            vals["source_id"] = self.appointment_source_id.id
        if self.appointment_medium_id:
            vals["medium_id"] = self.appointment_medium_id.id
        if self.appointment_campaign_id:
            vals["campaign_id"] = self.appointment_campaign_id.id
        if vals:
            lead.sudo().write(vals)
        return lead
