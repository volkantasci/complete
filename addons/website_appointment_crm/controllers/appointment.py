# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.website_appointment.controllers.appointment import (
    WebsiteAppointmentController,
)
from odoo.http import request


class WebsiteAppointmentCrmController(WebsiteAppointmentController):
    @http.route()
    def appointment_form_submit(self, appointment_type_id, **kwargs):
        site = request.env.website
        extra = {}
        if site:
            extra["appointment_website_id"] = site.id
        if extra:
            request.update_context(**extra)
        return super().appointment_form_submit(appointment_type_id, **kwargs)
