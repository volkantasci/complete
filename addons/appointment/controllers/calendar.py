# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
from datetime import UTC, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from odoo import _, fields, http
from odoo.addons.calendar.controllers.main import CalendarController
from odoo.http import request
from odoo.tools import email_normalize, single_email_re
from werkzeug.exceptions import NotFound


class AppointmentCalendarController(CalendarController):
    @http.route("/calendar/meeting/view", type="http", auth="calendar")
    def view_meeting(self, token, id, **kwargs):
        attendee = (
            request.env["calendar.attendee"]
            .sudo()
            .search(
                [
                    ("access_token", "=", token),
                    ("event_id", "=", int(id)),
                ],
                limit=1,
            )
        )
        if (
            attendee
            and attendee.event_id.appointment_type_id
            and not request.env.user._is_internal()
        ):
            return request.redirect(
                f"/calendar/view/{attendee.event_id.access_token}?partner_id={attendee.partner_id.id}"
            )
        return super().view_meeting(token, id, **kwargs)

    @http.route("/calendar/view/<string:access_token>", type="http", auth="public", website=True)
    def appointment_view_confirmation(self, access_token, partner_id=None, state=None, **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .with_context(active_test=False)
            .search([("access_token", "=", access_token)], limit=1)
        )
        if not event or not event.appointment_type_id:
            raise NotFound()

        app_type = event.appointment_type_id
        tz_name = request.session.get("appointment_tz") or app_type.appointment_tz or "UTC"
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            tz = ZoneInfo("UTC")
            tz_name = "UTC"

        start_local = event.start.replace(tzinfo=UTC).astimezone(tz)
        stop_local = event.stop.replace(tzinfo=UTC).astimezone(tz)
        date_label = start_local.strftime("%b %d, %Y").replace(" 0", " ")
        time_label = start_local.strftime("%I:%M %p").lstrip("0")

        # Build Google Calendar export URL
        gcal_dates = (
            f"{event.start.strftime('%Y%m%dT%H%M%SZ')}/{event.stop.strftime('%Y%m%dT%H%M%SZ')}"
        )
        gcal_params = {
            "action": "TEMPLATE",
            "text": event._get_customer_summary(),
            "dates": gcal_dates,
            "location": event.location or event.videocall_redirection or "",
        }
        google_url = f"https://www.google.com/calendar/render?{urlencode(gcal_params)}"
        ics_url = f"/calendar/ics/{event.id}/{event.access_token}"

        # Group submitted answers by question
        grouped_answers = []
        for question in app_type.question_ids:
            q_inputs = event.appointment_answer_input_ids.filtered(
                lambda inp, q=question: inp.question_id == q
            )
            if not q_inputs:
                continue
            vals = [
                inp.value_answer_id.name if inp.value_answer_id else inp.value_text_box
                for inp in q_inputs
            ]
            grouped_answers.append(
                {
                    "question": question.name,
                    "answer": ", ".join(v for v in vals if v),
                }
            )

        # Determine cancellation/reschedule eligibility
        now = fields.Datetime.now()
        cutoff_dt = event.start - timedelta(hours=app_type.min_cancellation_hours or 0.0)
        can_cancel_or_reschedule = bool(
            event.active and event.appointment_status != "cancelled" and now <= cutoff_dt
        )

        organizer = (
            event.user_id
            if (event.user_id and event.user_id.active and not event.user_id.share)
            else False
        )
        booker = event.appointment_booker_id or (
            request.env["res.partner"].sudo().browse(int(partner_id))
            if partner_id and str(partner_id).isdigit()
            else event.partner_id
        )

        return request.render(
            "appointment.appointment_validated",
            {
                "event": event,
                "appointment_type": app_type,
                "booker": booker,
                "organizer": organizer,
                "timezone": tz_name,
                "date_label": date_label,
                "time_label": time_label,
                "stop_local": stop_local,
                "google_url": google_url,
                "ics_url": ics_url,
                "grouped_answers": grouped_answers,
                "state": state or "",
                "can_cancel_or_reschedule": can_cancel_or_reschedule,
                "partner_id": partner_id or (booker.id if booker else ""),
            },
        )

    @http.route(
        "/calendar/<string:access_token>/add_attendees_from_emails",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def add_attendees_from_emails(self, access_token, emails_str="", **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .search([("access_token", "=", access_token), ("active", "=", True)], limit=1)
        )
        if not event or not event.appointment_type_id:
            return {"error": _("Appointment not found.")}
        if not event.appointment_type_id.allow_guests or event.appointment_status == "cancelled":
            return {"error": _("Adding guests is not permitted for this appointment.")}

        raw_items = re.split(r"[\s,;]+", (emails_str or "").strip())
        valid_emails = []
        seen = set()
        for item in raw_items:
            norm = email_normalize(item)
            if norm and single_email_re.match(norm) and norm not in seen:
                seen.add(norm)
                valid_emails.append(norm)
        if not valid_emails:
            return {"error": _("Please enter at least one valid email address.")}

        existing_count = len(event.partner_ids)
        if request.env.user._is_public() and existing_count + len(valid_emails) > 12:
            return {"error": _("Maximum guest limit reached for this booking.")}

        new_partners = event._find_or_create_partners(valid_emails)
        to_add = new_partners - event.partner_ids
        if to_add:
            event.sudo().write({"partner_ids": [(4, p.id) for p in to_add]})
        return {
            "added": [{"id": p.id, "name": p.name or p.email, "email": p.email} for p in to_add],
            "attendees": [
                {
                    "id": att.id,
                    "name": att.common_name or att.email,
                    "state": att.state,
                }
                for att in event.attendee_ids
            ],
        }

    @http.route(
        ["/calendar/<string:access_token>/cancel", "/calendar/cancel/<string:access_token>"],
        type="http",
        auth="public",
        website=True,
        methods=["POST"],
    )
    def appointment_cancel(self, access_token, partner_id=None, **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .with_context(active_test=False)
            .search([("access_token", "=", access_token)], limit=1)
        )
        if not event or not event.appointment_type_id:
            raise NotFound()
        app_type = event.appointment_type_id
        now = fields.Datetime.now()
        if event.start < now + timedelta(hours=app_type.min_cancellation_hours or 0.0):
            return request.redirect(f"/calendar/view/{event.access_token}?state=no_time_left")

        cancel_partner_ids = (
            [int(partner_id)] if (partner_id and str(partner_id).isdigit()) else None
        )
        event.action_cancel_meeting(partner_ids=cancel_partner_ids)
        return request.redirect(f"/calendar/view/{event.access_token}?state=cancel")

    @http.route(
        "/calendar/<string:access_token>/reschedule",
        type="http",
        auth="public",
        website=True,
        methods=["POST"],
    )
    def appointment_reschedule(self, access_token, **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .search([("access_token", "=", access_token), ("active", "=", True)], limit=1)
        )
        if not event or not event.appointment_type_id:
            raise NotFound()
        app_type = event.appointment_type_id
        now = fields.Datetime.now()
        if event.start < now + timedelta(hours=app_type.min_cancellation_hours or 0.0):
            return request.redirect(f"/calendar/view/{event.access_token}?state=no_time_left")

        if (
            not app_type.is_published
            and not event.appointment_invite_id
            and not request.env.user._is_internal()
        ):
            return request.redirect(f"/calendar/view/{event.access_token}?state=no_reschedule")

        params = {"reschedule_token": event.access_token}
        if event.appointment_invite_id:
            params.update(event.appointment_invite_id._get_redirect_url_parameters())
        return request.redirect(f"/appointment/{app_type.id}?{urlencode(params)}")

    @http.route(
        "/calendar/videocall/<string:access_token>", type="http", auth="public", website=True
    )
    def appointment_videocall_redirect(self, access_token, **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .search([("access_token", "=", access_token)], limit=1)
        )
        if not event or not event.videocall_location:
            raise NotFound()
        if event.videocall_source == "discuss":
            return request.redirect(f"/calendar/join_videocall/{event.access_token}")
        return request.redirect(event.videocall_location)

    @http.route("/calendar/ics/<string:access_token>.ics", type="http", auth="public", website=True)
    def appointment_ics_legacy_redirect(self, access_token, **kwargs):
        event = (
            request.env["calendar.event"]
            .sudo()
            .search([("access_token", "=", access_token)], limit=1)
        )
        if not event:
            raise NotFound()
        return request.redirect(f"/calendar/ics/{event.id}/{event.access_token}")
