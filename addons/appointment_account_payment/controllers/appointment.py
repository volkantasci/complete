# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re

from odoo import http
from odoo.addons.appointment.controllers.appointment import AppointmentController
from odoo.http import request

CALENDAR_VIEW_TOKEN_RE = re.compile(r"/calendar/view/([^?&/]+)")


class AppointmentAccountPaymentController(AppointmentController):
    @http.route()
    def appointment_form_submit(self, appointment_type_id, **kwargs):
        app_type = self._resolve_appointment_type(int(appointment_type_id))
        response = super().appointment_form_submit(appointment_type_id, **kwargs)
        if not app_type.has_payment_step or not response:
            return response
        location = response.headers.get("Location", "") if hasattr(response, "headers") else ""
        match = CALENDAR_VIEW_TOKEN_RE.search(location or "")
        if not match:
            return response
        event = (
            request.env["calendar.event"]
            .sudo()
            .with_context(active_test=False)
            .search([("access_token", "=", match.group(1))], limit=1)
        )
        if (
            event
            and event.appointment_invoice_id
            and event.appointment_payment_status == "pending"
        ):
            return request.redirect(event.appointment_invoice_id.get_portal_url())
        return response
