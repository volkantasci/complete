# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.appointment.controllers.calendar import AppointmentCalendarController
from odoo.http import request


class AppointmentAccountPaymentCalendarController(AppointmentCalendarController):
    @http.route()
    def appointment_cancel(self, access_token, partner_id=None, **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .with_context(active_test=False)
            .search([("access_token", "=", access_token)], limit=1)
        )
        if event and event.appointment_invoice_id and event.appointment_payment_status == "paid":
            return request.redirect(f"/calendar/view/{event.access_token}?state=paid_locked")
        return super().appointment_cancel(access_token, partner_id=partner_id, **kwargs)
