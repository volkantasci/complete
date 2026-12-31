# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    appointment_event_ids = fields.One2many(
        "calendar.event",
        "appointment_opportunity_id",
        string="Appointment Bookings",
    )
    appointment_count = fields.Integer(
        string="Appointment Bookings Count",
        compute="_compute_appointment_count",
    )

    @api.depends("appointment_event_ids")
    def _compute_appointment_count(self):
        for lead in self:
            lead.appointment_count = len(lead.appointment_event_ids)

    def action_open_appointment_bookings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Appointment Bookings"),
            "res_model": "calendar.event",
            "view_mode": "calendar,list,form",
            "domain": [("appointment_opportunity_id", "=", self.id)],
            "context": {
                "default_appointment_opportunity_id": self.id,
                "default_opportunity_id": self.id,
            },
        }
