# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import http
from odoo.addons.appointment.controllers.appointment import AppointmentController
from odoo.http import request
from werkzeug.exceptions import Forbidden, NotFound


class HrRecruitmentAppointmentController(AppointmentController):
    @http.route("/appointment/interview/<string:code>", type="http", auth="public", website=True)
    def interview_scheduling_page(self, code, **kwargs):
        applicant = (
            request.env["hr.applicant"]
            .sudo()
            .search([("interview_invite_code", "=", code)], limit=1)
        )
        if not applicant:
            raise NotFound()
        invite = applicant._ensure_interview_invite()
        return request.redirect(
            invite.book_url or f"/appointment/{applicant._interview_invite_type().id}"
        )

    @http.route(
        "/appointment/appointment_type/search_create_anytime",
        type="jsonrpc",
        auth="user",
    )
    def search_create_anytime(self, applicant_code=None, **kwargs):
        if not applicant_code:
            return super().search_create_anytime()
        applicant = (
            request.env["hr.applicant"]
            .sudo()
            .search([("interview_invite_code", "=", applicant_code)], limit=1)
        )
        if not applicant:
            raise Forbidden()
        app_type = applicant._interview_invite_type()
        invite = applicant._ensure_interview_invite()
        result = self.get_calendar_slot_editor_info(app_type.id)
        result["invite_url"] = invite.book_url
        return result
