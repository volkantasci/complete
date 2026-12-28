# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
import base64
import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from odoo import _, fields, http
from odoo.addons.base.models.res_partner import _tz_get
from odoo.addons.phone_validation.tools import phone_validation
from odoo.addons.portal.controllers.portal import pager as portal_pager
from odoo.http import request
from odoo.tools import email_normalize, single_email_re
from werkzeug.exceptions import Forbidden, NotFound

SLUG_ID_RE = re.compile(r"(?:^|-)(\d+)$")


def _parse_id_list(raw):
    if not raw:
        return []
    if isinstance(raw, list):
        return [int(x) for x in raw if str(x).isdigit()]
    text = str(raw).strip()
    if not text:
        return []
    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, (list, tuple, set)):
            return [int(x) for x in parsed if str(x).isdigit()]
        if isinstance(parsed, int):
            return [parsed]
    except Exception:
        pass
    return [int(p) for p in re.findall(r"\d+", text)]


def _to_raw_bytes(val):
    if not val:
        return b""
    if hasattr(val, "content"):
        val = val.content
    if isinstance(val, (bytes, bytearray)):
        try:
            decoded = base64.b64decode(val, validate=True)
            if decoded[:4] in (
                b"\x89PNG",
                b"\xff\xd8\xff\xe0",
                b"\xff\xd8\xff\xe1",
                b"RIFF",
                b"GIF8",
            ):
                return decoded
        except Exception:
            pass
        return bytes(val)
    if isinstance(val, str):
        return base64.b64decode(val)
    return b""


class AppointmentController(http.Controller):
    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _resolve_appointment_type(self, slug):
        if isinstance(slug, int):
            rec_id = slug
        else:
            match = SLUG_ID_RE.search(str(slug or "").strip())
            if not match:
                raise NotFound()
            rec_id = int(match.group(1))
        app_type = (
            request.env["appointment.type"].sudo().with_context(active_test=False).browse(rec_id)
        )
        if not app_type.exists():
            raise NotFound()
        return app_type

    def _validate_invite_and_access(
        self,
        appointment_types,
        invite_token=None,
        filter_appointment_type_ids=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
    ):
        """Enforce publication, country, and signed invite_token anti-tampering checks (A5)."""
        invite = request.env["appointment.invite"].sudo()
        req_app_ids = _parse_id_list(filter_appointment_type_ids)
        req_staff_ids = _parse_id_list(filter_staff_user_ids)
        req_res_ids = _parse_id_list(filter_resource_ids)

        if invite_token:
            invite = invite.search([("access_token", "=", invite_token)], limit=1)
            if not invite:
                raise Forbidden()
            if req_app_ids:
                if invite.appointment_type_ids and not set(req_app_ids).issubset(
                    set(invite.appointment_type_ids.ids)
                ):
                    raise Forbidden()
            if invite.staff_user_ids:
                if req_staff_ids and not set(req_staff_ids).issubset(
                    set(invite.staff_user_ids.ids)
                ):
                    raise Forbidden()
                if not req_staff_ids:
                    req_staff_ids = invite.staff_user_ids.ids
            elif req_staff_ids and invite.appointment_type_count == 1:
                # Invite did not specify staff filters; tampering with extra filter_staff_user_ids
                allowed = set(invite.appointment_type_ids.staff_user_ids.ids)
                if not set(req_staff_ids).issubset(allowed):
                    raise Forbidden()
            if invite.resource_ids:
                if req_res_ids and not set(req_res_ids).issubset(set(invite.resource_ids.ids)):
                    raise Forbidden()
                if not req_res_ids:
                    req_res_ids = invite.resource_ids.ids
            elif req_res_ids and invite.appointment_type_count == 1:
                allowed = set(invite.appointment_type_ids.resource_ids.ids)
                if not set(req_res_ids).issubset(allowed):
                    raise Forbidden()

            req_users = (
                request.env["res.users"].sudo().browse(req_staff_ids) if req_staff_ids else None
            )
            req_res = (
                request.env["appointment.resource"].sudo().browse(req_res_ids)
                if req_res_ids
                else None
            )
            if not invite._check_appointments_params(
                appointment_types, users=req_users, resources=req_res
            ):
                raise Forbidden()
        else:
            is_internal = request.env.user._is_internal()
            for app_type in appointment_types:
                if not app_type.is_published and not is_internal:
                    raise Forbidden()
                if app_type.country_ids and not is_internal:
                    visitor_country = request.env.user.partner_id.country_id
                    if visitor_country and visitor_country not in app_type.country_ids:
                        raise Forbidden()

        return invite, req_staff_ids, req_res_ids

    def _get_timezone(self, app_type, requested_tz=None):
        valid_tzs = {tz for tz, _label in _tz_get(request.env["res.partner"])}
        if requested_tz and requested_tz in valid_tzs:
            return requested_tz
        if request.session.get("appointment_tz") in valid_tzs:
            return request.session["appointment_tz"]
        if not request.env.user._is_public() and request.env.user.tz in valid_tzs:
            return request.env.user.tz
        return app_type.appointment_tz or "UTC"

    # ------------------------------------------------------------------
    # Short Link Resolver & Directory
    # ------------------------------------------------------------------

    @http.route("/book/<string:short_code>", type="http", auth="public", website=True)
    def appointment_invite_redirect(self, short_code, **kwargs):
        invite = (
            request.env["appointment.invite"]
            .sudo()
            .search([("short_code", "=", short_code)], limit=1)
        )
        if not invite:
            raise NotFound()
        return request.redirect(invite.redirect_url)

    @http.route("/calendar", type="http", auth="public", website=True)
    def legacy_calendar_redirect(self, **kwargs):
        query = urlencode(kwargs)
        target = f"/appointment?{query}" if query else "/appointment"
        return request.redirect(target, code=301)

    @http.route(
        ["/appointment", "/appointment/page/<int:page>"],
        type="http",
        auth="public",
        website=True,
    )
    def appointment_type_index(
        self,
        page=1,
        invite_token=None,
        filter_appointment_type_ids=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
        **kwargs,
    ):
        AppointmentType = request.env["appointment.type"].sudo()
        invite = request.env["appointment.invite"].sudo()
        domain = [("active", "=", True)]

        if invite_token:
            invite = invite.search([("access_token", "=", invite_token)], limit=1)
            if not invite:
                raise Forbidden()
            allowed_ids = invite.appointment_type_ids.ids
            req_ids = _parse_id_list(filter_appointment_type_ids)
            if req_ids:
                if allowed_ids and not set(req_ids).issubset(set(allowed_ids)):
                    raise Forbidden()
                domain.append(("id", "in", req_ids))
            elif allowed_ids:
                domain.append(("id", "in", allowed_ids))
        else:
            if not request.env.user._is_internal():
                domain.append(("is_published", "=", True))
            req_ids = _parse_id_list(filter_appointment_type_ids)
            if req_ids:
                domain.append(("id", "in", req_ids))

        all_types = AppointmentType.search(domain, order="sequence, id")
        if not invite_token and not request.env.user._is_internal():
            visitor_country = request.env.user.partner_id.country_id
            all_types = all_types.filtered(
                lambda at: (
                    not at.country_ids or not visitor_country or visitor_country in at.country_ids
                )
            )

        step = 12
        total = len(all_types)
        url_args = {}
        if invite_token:
            url_args["invite_token"] = invite_token
        if filter_appointment_type_ids:
            url_args["filter_appointment_type_ids"] = filter_appointment_type_ids
        if filter_staff_user_ids:
            url_args["filter_staff_user_ids"] = filter_staff_user_ids
        if filter_resource_ids:
            url_args["filter_resource_ids"] = filter_resource_ids

        pager_data = portal_pager(
            url="/appointment",
            total=total,
            page=page,
            step=step,
            url_args=url_args,
        )
        paged_types = all_types[pager_data["offset"] : pager_data["offset"] + step]
        query_suffix = f"?{urlencode(url_args)}" if url_args else ""

        return request.render(
            "appointment.appointments_list_layout",
            {
                "appointment_types": paged_types,
                "invite": invite,
                "pager": pager_data,
                "query_suffix": query_suffix,
                "is_appointment_manager": request.env.user.has_group(
                    "appointment.group_appointment_manager"
                ),
            },
        )

    # ------------------------------------------------------------------
    # Step 1 — Date, Time & Entity Selection
    # ------------------------------------------------------------------

    @http.route(
        "/calendar/<string:appointment_type_slug>", type="http", auth="public", website=True
    )
    def legacy_calendar_type_redirect(self, appointment_type_slug, **kwargs):
        query = urlencode(kwargs)
        target = f"/appointment/{appointment_type_slug}"
        if query:
            target = f"{target}?{query}"
        return request.redirect(target, code=301)

    @http.route(
        "/appointment/<string:appointment_type_slug>",
        type="http",
        auth="public",
        website=True,
    )
    def appointment_type_page(
        self,
        appointment_type_slug,
        invite_token=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
        timezone=None,
        asked_capacity=None,
        state=None,
        reschedule_token=None,
        **kwargs,
    ):
        app_type = self._resolve_appointment_type(appointment_type_slug)
        invite, staff_ids, res_ids = self._validate_invite_and_access(
            app_type,
            invite_token=invite_token,
            filter_staff_user_ids=filter_staff_user_ids,
            filter_resource_ids=filter_resource_ids,
        )
        tz_name = self._get_timezone(app_type, requested_tz=timezone)
        request.session["appointment_tz"] = tz_name

        # Compute available staff/resources subset
        users = (
            app_type.staff_user_ids.filtered(lambda u: u.id in staff_ids)
            if staff_ids
            else app_type.staff_user_ids
        )
        resources = (
            app_type.resource_ids.filtered(lambda r: r.id in res_ids)
            if res_ids
            else app_type.resource_ids
        )

        # Determine capacity choices for capacity-managed types
        if app_type.manage_capacity:
            if app_type.schedule_based_on == "resources":
                max_cap = sum(resources.mapped("capacity")) if resources else 1
                if app_type.slot_interval_capacity > 0:
                    max_cap = min(max_cap, app_type.slot_interval_capacity)
            else:
                max_cap = max(app_type.user_capacity, 1)
            default_cap = 2 if max_cap >= 2 else 1
            chosen_cap = int(asked_capacity) if str(asked_capacity or "").isdigit() else default_cap
            chosen_cap = max(1, min(chosen_cap, max_cap))
        else:
            max_cap = 1
            chosen_cap = 1

        # Reschedule context
        reschedule_event = request.env["calendar.event"].sudo()
        if reschedule_token:
            reschedule_event = reschedule_event.search(
                [("access_token", "=", reschedule_token)], limit=1
            )
            if reschedule_event and reschedule_event.total_capacity_reserved > 0:
                chosen_cap = reschedule_event.total_capacity_reserved

        months = app_type._get_appointment_slots(
            tz_name,
            filter_users=users if app_type.schedule_based_on == "users" else None,
            filter_resources=resources if app_type.schedule_based_on == "resources" else None,
            asked_capacity=chosen_cap,
        )

        # If default capacity 2 returned no slots, gracefully fall back to 1
        if not months and app_type.manage_capacity and chosen_cap > 1 and not asked_capacity:
            chosen_cap = 1
            months = app_type._get_appointment_slots(
                tz_name,
                filter_users=users if app_type.schedule_based_on == "users" else None,
                filter_resources=resources if app_type.schedule_based_on == "resources" else None,
                asked_capacity=1,
            )

        all_timezones = [tz for tz, _lbl in _tz_get(request.env["res.partner"])]
        first_available_date = None
        for m in months:
            for wk in m["weeks"]:
                for cell in wk:
                    if cell["slots"]:
                        first_available_date = cell["day_str"]
                        break
                if first_available_date:
                    break
            if first_available_date:
                break

        # Serialize initial availability data cleanly for frontend JS
        serialized_months = []
        for m in months:
            serialized_months.append(
                {
                    "month": m["month"],
                    "year": m["year"],
                    "month_num": m["month_num"],
                    "weeks": [
                        [
                            {
                                "day_str": c["day_str"],
                                "day_num": c["day_num"],
                                "in_month": c["in_month"],
                                "is_weekend": c["is_weekend"],
                                "is_today": c["is_today"],
                                "is_past": c["is_past"],
                                "slots": c["slots"],
                            }
                            for c in wk
                        ]
                        for wk in m["weeks"]
                    ],
                }
            )

        return request.render(
            "appointment.appointment_info",
            {
                "appointment_type": app_type,
                "invite": invite,
                "invite_token": invite_token or "",
                "filter_staff_user_ids": json.dumps(staff_ids) if staff_ids else "",
                "filter_resource_ids": json.dumps(res_ids) if res_ids else "",
                "users": users,
                "resources": resources,
                "timezone": tz_name,
                "all_timezones": all_timezones,
                "asked_capacity": chosen_cap,
                "max_capacity": max_cap,
                "months": months,
                "initial_months_json": json.dumps(serialized_months),
                "first_available_date": first_available_date or "",
                "state": state or "",
                "reschedule_event": reschedule_event,
                "reschedule_token": reschedule_token or "",
                "is_appointment_manager": request.env.user.has_group(
                    "appointment.group_appointment_manager"
                ),
            },
        )

    # ------------------------------------------------------------------
    # JSON-RPC Availability, Upcoming Bookings & Public Avatars
    # ------------------------------------------------------------------

    @http.route(
        "/appointment/<int:appointment_type_id>/get_availability_data",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def get_availability_data(
        self,
        appointment_type_id,
        timezone=None,
        staff_user_id=None,
        resource_id=None,
        asked_capacity=1,
        invite_token=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
        **kwargs,
    ):
        app_type = self._resolve_appointment_type(appointment_type_id)
        _invite, staff_ids, res_ids = self._validate_invite_and_access(
            app_type,
            invite_token=invite_token,
            filter_staff_user_ids=filter_staff_user_ids,
            filter_resource_ids=filter_resource_ids,
        )
        tz_name = self._get_timezone(app_type, requested_tz=timezone)
        request.session["appointment_tz"] = tz_name

        users = app_type.staff_user_ids
        if staff_ids:
            users = users.filtered(lambda u: u.id in staff_ids)
        if staff_user_id and str(staff_user_id).isdigit():
            chosen_u = users.filtered(lambda u: u.id == int(staff_user_id))
            if chosen_u:
                users = chosen_u

        resources = app_type.resource_ids
        if res_ids:
            resources = resources.filtered(lambda r: r.id in res_ids)
        if resource_id and str(resource_id).isdigit():
            chosen_r = resources.filtered(lambda r: r.id == int(resource_id))
            if chosen_r:
                resources = chosen_r

        cap = max(int(asked_capacity or 1), 1)
        months = app_type._get_appointment_slots(
            tz_name,
            filter_users=users if app_type.schedule_based_on == "users" else None,
            filter_resources=resources if app_type.schedule_based_on == "resources" else None,
            asked_capacity=cap,
        )
        serialized_months = []
        first_month_idx = 0
        first_date = None
        for idx, m in enumerate(months):
            has_any = False
            s_weeks = []
            for wk in m["weeks"]:
                s_wk = []
                for c in wk:
                    if c["slots"] and first_date is None:
                        first_date = c["day_str"]
                        first_month_idx = idx
                    if c["slots"]:
                        has_any = True
                    s_wk.append(
                        {
                            "day_str": c["day_str"],
                            "day_num": c["day_num"],
                            "in_month": c["in_month"],
                            "is_weekend": c["is_weekend"],
                            "is_today": c["is_today"],
                            "is_past": c["is_past"],
                            "slots": c["slots"],
                        }
                    )
                s_weeks.append(s_wk)
            serialized_months.append(
                {
                    "month": m["month"],
                    "year": m["year"],
                    "month_num": m["month_num"],
                    "has_slots": has_any,
                    "weeks": s_weeks,
                }
            )

        max_cap = 1
        if app_type.manage_capacity:
            if app_type.schedule_based_on == "resources":
                max_cap = sum(resources.mapped("capacity")) or 1
                if app_type.slot_interval_capacity > 0:
                    max_cap = min(max_cap, app_type.slot_interval_capacity)
            else:
                max_cap = max(app_type.user_capacity, 1)

        return {
            "timezone": tz_name,
            "months": serialized_months,
            "first_month_index": first_month_idx,
            "first_available_date": first_date,
            "max_capacity": max_cap,
            "asked_capacity": cap,
            "selected_staff_user_id": int(staff_user_id)
            if str(staff_user_id or "").isdigit()
            else False,
            "selected_resource_id": int(resource_id) if str(resource_id or "").isdigit() else False,
        }

    @http.route(
        "/appointment/get_upcoming_appointments", type="jsonrpc", auth="public", website=True
    )
    def get_upcoming_appointments(self, access_tokens=None, timezone=None, **kwargs):
        now = fields.Datetime.now()
        Event = request.env["calendar.event"].sudo()
        events = Event.browse()
        if not request.env.user._is_public():
            events |= request.env.user.partner_id.upcoming_appointment_ids
        tokens = [t for t in (access_tokens or []) if isinstance(t, str) and t]
        if tokens:
            events |= Event.search(
                [
                    ("active", "=", True),
                    ("access_token", "in", tokens[:20]),
                    ("appointment_type_id", "!=", False),
                    ("stop", ">=", now),
                    ("appointment_status", "in", ("request", "booked", "attended")),
                ],
                order="start asc",
                limit=20,
            )
        events = events.sorted(key=lambda e: e.start)[:20]
        tz = ZoneInfo(timezone or request.session.get("appointment_tz") or "UTC")
        out = []
        for ev in events:
            local_start = ev.start.replace(tzinfo=UTC).astimezone(tz)
            out.append(
                {
                    "id": ev.id,
                    "name": ev.appointment_type_id.name or ev.name,
                    "access_token": ev.access_token,
                    "start_formatted": local_start.strftime("%a, %b %d, %Y, %I:%M %p").replace(
                        " 0", " "
                    ),
                    "url": f"/calendar/view/{ev.access_token}",
                }
            )
        return out

    @http.route(
        "/appointment/<int:appointment_type_id>/avatar",
        type="http",
        auth="public",
        website=True,
    )
    def appointment_staff_avatar(
        self, appointment_type_id, user_id=None, avatar_size=256, **kwargs
    ):
        app_type = self._resolve_appointment_type(appointment_type_id)
        if not app_type.show_avatars or not user_id or not str(user_id).isdigit():
            raise NotFound()
        staff = app_type.staff_user_ids.filtered(lambda u: u.id == int(user_id))
        if not staff:
            raise NotFound()
        field_name = "avatar_128" if int(avatar_size or 256) <= 128 else "avatar_256"
        raw = _to_raw_bytes(staff[0][field_name])
        if not raw:
            raise NotFound()
        return request.make_response(raw, headers=[("Content-Type", "image/png")])

    @http.route(
        "/appointment/<int:appointment_type_id>/resource_avatar",
        type="http",
        auth="public",
        website=True,
    )
    def appointment_resource_avatar(
        self, appointment_type_id, resource_id=None, avatar_size=256, **kwargs
    ):
        app_type = self._resolve_appointment_type(appointment_type_id)
        if not app_type.show_avatars or not resource_id or not str(resource_id).isdigit():
            raise NotFound()
        res = app_type.resource_ids.filtered(lambda r: r.id == int(resource_id))
        if not res:
            raise NotFound()
        field_name = "avatar_128" if int(avatar_size or 256) <= 128 else "avatar_256"
        raw = _to_raw_bytes(res[0][field_name])
        if not raw:
            raise NotFound()
        return request.make_response(raw, headers=[("Content-Type", "image/png")])

    @http.route(
        "/appointment/<int:appointment_type_id>/cover",
        type="http",
        auth="public",
        website=True,
    )
    def appointment_type_cover(self, appointment_type_id, invite_token=None, **kwargs):
        app_type = self._resolve_appointment_type(appointment_type_id)
        self._validate_invite_and_access(app_type, invite_token=invite_token)
        raw = _to_raw_bytes(app_type.image_1920)
        if not raw:
            raise NotFound()
        return request.make_response(
            raw,
            headers=[
                ("Content-Type", "image/png"),
                ("Cache-Control", "public, max-age=3600"),
            ],
        )

    # ------------------------------------------------------------------
    # Step 2 — Attendee Details & Custom Questions
    # ------------------------------------------------------------------

    @http.route(
        "/appointment/<string:appointment_type_slug>/info",
        type="http",
        auth="public",
        website=True,
    )
    def appointment_type_info_form(
        self,
        appointment_type_slug,
        date_time=None,
        duration=None,
        staff_user_id=None,
        resource_selected_id=None,
        asked_capacity=1,
        timezone=None,
        invite_token=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
        error_message=None,
        **kwargs,
    ):
        app_type = self._resolve_appointment_type(appointment_type_slug)
        invite, staff_ids, res_ids = self._validate_invite_and_access(
            app_type,
            invite_token=invite_token,
            filter_staff_user_ids=filter_staff_user_ids,
            filter_resource_ids=filter_resource_ids,
        )
        if not date_time:
            raise NotFound()

        tz_name = self._get_timezone(app_type, requested_tz=timezone)
        start_utc = self._parse_slot_utc(date_time, tz_name)
        if not start_utc:
            raise NotFound()

        try:
            dur = float(duration) if duration else app_type.appointment_duration
        except (TypeError, ValueError) as err:
            raise NotFound() from err
        if dur <= 0:
            raise NotFound()
        if app_type.category != "custom" and abs(dur - app_type.appointment_duration) > 1e-3:
            raise NotFound()

        asked_cap = max(int(asked_capacity or 1), 1)
        staff_user = request.env["res.users"].sudo()
        if staff_user_id and str(staff_user_id).isdigit():
            staff_user = app_type.staff_user_ids.filtered(lambda u: u.id == int(staff_user_id))
            if not staff_user:
                raise NotFound()
            if staff_ids and staff_user.id not in staff_ids:
                raise Forbidden()

        selected_res = request.env["appointment.resource"].sudo()
        if resource_selected_id and str(resource_selected_id).isdigit():
            selected_res = app_type.resource_ids.filtered(
                lambda r: r.id == int(resource_selected_id)
            )
            if not selected_res:
                raise NotFound()
            if res_ids and selected_res.id not in res_ids:
                raise Forbidden()

        # Verify slot is still valid before displaying Step 2
        if not app_type._check_appointment_is_valid_slot(
            start_utc,
            dur,
            staff_user=staff_user or None,
            resources=selected_res or None,
            asked_capacity=asked_cap,
        ):
            raise NotFound()

        # Resolve display staff member if user-based and auto-picked
        display_staff = staff_user
        if app_type.schedule_based_on == "users" and not display_staff:
            cand_users = (
                app_type.staff_user_ids.filtered(lambda u: u.id in staff_ids)
                if staff_ids
                else app_type.staff_user_ids
            )
            for u in cand_users:
                if app_type._slot_availability_is_user_available(
                    u, start_utc, start_utc + timedelta(hours=dur), asked_capacity=asked_cap
                ):
                    display_staff = u
                    break

        visitor_tz = ZoneInfo(tz_name)
        local_start = start_utc.replace(tzinfo=UTC).astimezone(visitor_tz)
        formatted_slot = local_start.strftime("%b %d, %Y - %I:%M %p").replace(" 0", " ")

        partner = (
            request.env.user.partner_id
            if not request.env.user._is_public()
            else request.env["res.partner"]
        )
        phone_question = app_type.question_ids.filtered(lambda q: q.question_type == "phone")[:1]
        other_questions = app_type.question_ids - phone_question

        return request.render(
            "appointment.appointment_form",
            {
                "appointment_type": app_type,
                "invite": invite,
                "invite_token": invite_token or "",
                "filter_staff_user_ids": filter_staff_user_ids or "",
                "filter_resource_ids": filter_resource_ids or "",
                "datetime_str": start_utc.strftime("%Y-%m-%d %H:%M:%S"),
                "formatted_slot": formatted_slot,
                "duration": dur,
                "timezone": tz_name,
                "asked_capacity": asked_cap,
                "staff_user": display_staff,
                "staff_user_id": staff_user.id
                if staff_user
                else (display_staff.id if display_staff else ""),
                "resource_selected": selected_res,
                "resource_selected_id": selected_res.id if selected_res else "",
                "partner_data": {
                    "name": partner.name or "",
                    "email": partner.email or "",
                    "phone": partner.phone or "",
                },
                "phone_question": phone_question,
                "other_questions": other_questions,
                "is_public_user": request.env.user._is_public(),
                "error_message": error_message or "",
            },
        )

    # ------------------------------------------------------------------
    # Step 2 Submission & Reschedule Submission
    # ------------------------------------------------------------------

    @http.route(
        "/appointment/<int:appointment_type_id>/submit",
        type="http",
        auth="public",
        website=True,
        methods=["POST"],
    )
    def appointment_form_submit(
        self,
        appointment_type_id,
        datetime_str=None,
        duration_str=None,
        name=None,
        email=None,
        phone=None,
        staff_user_id=None,
        resource_selected_id=None,
        asked_capacity=1,
        timezone=None,
        invite_token=None,
        filter_staff_user_ids=None,
        filter_resource_ids=None,
        email_lst=None,
        **kwargs,
    ):
        app_type = self._resolve_appointment_type(appointment_type_id)
        invite, staff_ids, res_ids = self._validate_invite_and_access(
            app_type,
            invite_token=invite_token,
            filter_staff_user_ids=filter_staff_user_ids,
            filter_resource_ids=filter_resource_ids,
        )
        tz_name = self._get_timezone(app_type, requested_tz=timezone)
        start_utc = self._parse_slot_utc(datetime_str, tz_name)
        if not start_utc:
            raise NotFound()
        try:
            dur = float(duration_str) if duration_str else app_type.appointment_duration
        except (TypeError, ValueError) as err:
            raise NotFound() from err
        if dur <= 0:
            raise NotFound()
        stop_utc = start_utc + timedelta(hours=dur)
        asked_cap = max(int(asked_capacity or 1), 1)

        # Parse and validate guests (<= 10 distinct emails for public visitors)
        guest_emails = []
        if app_type.allow_guests and email_lst:
            raw_items = re.split(r"[\s,;]+", email_lst.strip())
            seen = set()
            for item in raw_items:
                norm = email_normalize(item)
                if norm and single_email_re.match(norm) and norm not in seen:
                    seen.add(norm)
                    guest_emails.append(norm)
            if request.env.user._is_public() and len(guest_emails) > 10:
                return self.appointment_type_info_form(
                    app_type.id,
                    date_time=start_utc.strftime("%Y-%m-%d %H:%M:%S"),
                    duration=dur,
                    staff_user_id=staff_user_id,
                    resource_selected_id=resource_selected_id,
                    asked_capacity=asked_cap,
                    timezone=tz_name,
                    invite_token=invite_token,
                    filter_staff_user_ids=filter_staff_user_ids,
                    filter_resource_ids=filter_resource_ids,
                    error_message=_("You may invite at most 10 guest email addresses."),
                )

        # Re-verify live availability (race-condition guard)
        staff_user = request.env["res.users"].sudo()
        booking_line_vals = []
        if app_type.schedule_based_on == "users":
            cand_users = (
                app_type.staff_user_ids.filtered(lambda u: u.id in staff_ids)
                if staff_ids
                else app_type.staff_user_ids
            )
            explicit_staff = bool(staff_user_id and str(staff_user_id).isdigit())
            specific = (
                cand_users.filtered(lambda u: u.id == int(staff_user_id))
                if explicit_staff
                else app_type.staff_user_ids.browse()
            )
            if explicit_staff and not specific:
                # A staff user outside the appointment type is rejected before
                # any lock is taken (R49).
                return self._redirect_slot_failed(
                    app_type,
                    "failed-staff-user",
                    invite_token,
                    filter_staff_user_ids,
                    filter_resource_ids,
                )
            if specific:
                # Lock the chosen staff user before recomputing availability (R49).
                self._lock_for_booking(app_type, specific)
                if app_type._slot_availability_is_user_available(
                    specific[0], start_utc, stop_utc, asked_capacity=asked_cap
                ):
                    staff_user = specific[0]
            if not staff_user and not (
                explicit_staff and not app_type.is_auto_assign
            ):
                if not specific:
                    # Auto-assignment draws from the candidate pool: lock it first.
                    self._lock_for_booking(app_type, cand_users)
                for u in cand_users:
                    if app_type._slot_availability_is_user_available(
                        u, start_utc, stop_utc, asked_capacity=asked_cap
                    ):
                        staff_user = u
                        break
            if not staff_user:
                return self._redirect_slot_failed(
                    app_type,
                    "failed-staff-user",
                    invite_token,
                    filter_staff_user_ids,
                    filter_resource_ids,
                )
            booking_line_vals = [{"capacity_reserved": asked_cap}]
        else:
            cand_res = (
                app_type.resource_ids.filtered(lambda r: r.id in res_ids)
                if res_ids
                else app_type.resource_ids
            )
            if resource_selected_id and str(resource_selected_id).isdigit():
                specific = cand_res.filtered(lambda r: r.id == int(resource_selected_id))
                if not specific:
                    # A resource outside the appointment type is rejected before
                    # any lock is taken (R49).
                    return self._redirect_slot_failed(
                        app_type,
                        "failed-resource",
                        invite_token,
                        filter_staff_user_ids,
                        filter_resource_ids,
                    )
                cand_res = specific
            # Lock the selected resources after validating they belong to the
            # appointment type, before rechecking availability (R49).
            self._lock_for_booking(app_type, cand_res)
            if not app_type._check_appointment_is_valid_slot(
                start_utc, dur, resources=cand_res, asked_capacity=asked_cap
            ):
                return self._redirect_slot_failed(
                    app_type,
                    "failed-resource",
                    invite_token,
                    filter_staff_user_ids,
                    filter_resource_ids,
                )
            allocs = app_type._get_resources_for_capacity(cand_res, start_utc, stop_utc, asked_cap)
            if not allocs:
                return self._redirect_slot_failed(
                    app_type,
                    "failed-resource",
                    invite_token,
                    filter_staff_user_ids,
                    filter_resource_ids,
                )
            booking_line_vals = [
                {"appointment_resource_id": res.id, "capacity_reserved": cap_r}
                for res, cap_r in allocs
            ]

        # Extract phone from either explicit phone field or phone question input
        phone_val = (phone or "").strip()
        for q in app_type.question_ids.filtered(lambda q: q.question_type == "phone"):
            q_val = (kwargs.get(f"question_{q.id}") or "").strip()
            if q_val and not phone_val:
                phone_val = q_val

        customer = self._resolve_or_create_customer(name, email, phone_val)
        guests = request.env["calendar.event"].sudo()._find_or_create_partners(guest_emails)
        guests -= customer

        # Collect submitted answers
        answer_inputs_vals, description_lines = self._extract_question_answers(
            app_type, customer, phone_val, kwargs
        )
        description_html = "<br/>".join(description_lines) if description_lines else False
        event_title = f"{customer.name} - {app_type.name}"

        ev_vals = app_type._prepare_calendar_event_values(
            asked_capacity=asked_cap,
            booking_line_values=booking_line_vals,
            description=description_html,
            duration=dur,
            appointment_invite=invite,
            guests=guests,
            name=event_title,
            customer=customer,
            staff_user=staff_user,
            start_utc=start_utc,
            stop_utc=stop_utc,
        )
        event = request.env["calendar.event"].sudo().create(ev_vals)

        # Mark booker and assigned staff attendees as accepted
        accepted_partner_ids = {customer.id}
        if staff_user:
            accepted_partner_ids.add(staff_user.partner_id.id)
        event.attendee_ids.filtered(
            lambda att: att.partner_id.id in accepted_partner_ids
        ).sudo().write({"state": "accepted"})

        # Persist custom question answer inputs
        if answer_inputs_vals:
            for iv in answer_inputs_vals:
                iv["calendar_event_id"] = event.id
            request.env["appointment.answer.input"].sudo().create(answer_inputs_vals)

        # Post chatter booking card
        event._post_appointment_booking_chatter()

        # Store token in session for upcoming-booking banner
        recent = list(request.session.get("appointment_tokens", []))
        if event.access_token and event.access_token not in recent:
            recent.insert(0, event.access_token)
            request.session["appointment_tokens"] = recent[:20]

        params = urlencode({"partner_id": customer.id, "state": "new"})
        return request.redirect(f"/calendar/view/{event.access_token}?{params}")

    @http.route(
        "/appointment/<int:appointment_type_id>/submit_reschedule",
        type="http",
        auth="public",
        website=True,
        methods=["POST"],
    )
    def appointment_submit_reschedule(
        self,
        appointment_type_id,
        reschedule_token=None,
        datetime_str=None,
        duration_str=None,
        staff_user_id=None,
        resource_selected_id=None,
        timezone=None,
        **kwargs,
    ):
        app_type = self._resolve_appointment_type(appointment_type_id)
        event = (
            request.env["calendar.event"]
            .sudo()
            .search([("access_token", "=", reschedule_token)], limit=1)
        )
        if not event or event.appointment_type_id != app_type:
            raise NotFound()

        # Enforce cancellation/reschedule cutoff
        now = fields.Datetime.now()
        if event.start < now + timedelta(hours=app_type.min_cancellation_hours or 0.0):
            return request.redirect(f"/calendar/view/{event.access_token}?state=no_time_left")

        tz_name = self._get_timezone(app_type, requested_tz=timezone)
        start_utc = self._parse_slot_utc(datetime_str, tz_name)
        if not start_utc:
            raise NotFound()
        dur = float(duration_str) if duration_str else app_type.appointment_duration
        stop_utc = start_utc + timedelta(hours=dur)
        asked_cap = max(event.total_capacity_reserved or 1, 1)

        update_vals = {"start": start_utc, "stop": stop_utc, "duration": dur}
        if app_type.schedule_based_on == "users":
            staff_user = request.env["res.users"].sudo()
            explicit_staff = bool(staff_user_id and str(staff_user_id).isdigit())
            if explicit_staff:
                staff_user = app_type.staff_user_ids.filtered(
                    lambda u: u.id == int(staff_user_id)
                )
                if not staff_user:
                    return request.redirect(
                        f"/appointment/{app_type.id}?reschedule_token={event.access_token}&state=failed-staff-user"
                    )
            lock_targets = staff_user if explicit_staff else app_type.staff_user_ids
            self._lock_for_booking(app_type, lock_targets)
            if not staff_user:
                for u in app_type.staff_user_ids:
                    if app_type._slot_availability_is_user_available(
                        u, start_utc, stop_utc, asked_capacity=asked_cap
                    ):
                        staff_user = u
                        break
            if not staff_user:
                return request.redirect(
                    f"/appointment/{app_type.id}?reschedule_token={event.access_token}&state=failed-staff-user"
                )
            update_vals["user_id"] = staff_user.id
        else:
            cand_res = app_type.resource_ids
            if resource_selected_id and str(resource_selected_id).isdigit():
                cand_res = cand_res.filtered(lambda r: r.id == int(resource_selected_id))
                if not cand_res:
                    return request.redirect(
                        f"/appointment/{app_type.id}?reschedule_token={event.access_token}&state=failed-resource"
                    )
            self._lock_for_booking(app_type, cand_res)
            allocs = app_type._get_resources_for_capacity(cand_res, start_utc, stop_utc, asked_cap)
            if not allocs:
                return request.redirect(
                    f"/appointment/{app_type.id}?reschedule_token={event.access_token}&state=failed-resource"
                )
            update_vals["booking_line_ids"] = [(5, 0, 0)] + [
                (0, 0, {"appointment_resource_id": res.id, "capacity_reserved": cap_r})
                for res, cap_r in allocs
            ]

        new_status = app_type._get_default_appointment_status(
            start_utc, stop_utc, asked_capacity=asked_cap, exclude_event_id=event.id
        )
        update_vals["appointment_status"] = new_status
        event.sudo().write(update_vals)
        event.sudo().message_post(body=_("Appointment rescheduled."))
        return request.redirect(f"/calendar/view/{event.access_token}?state=rescheduled")

    # ------------------------------------------------------------------
    # Backend Calendar Slot-Editor JSON-RPC Endpoints
    # ------------------------------------------------------------------

    @http.route(
        "/appointment/appointment_type/get_calendar_slot_editor_info",
        type="jsonrpc",
        auth="user",
    )
    def get_calendar_slot_editor_info(self, appointment_type_id):
        app_type = request.env["appointment.type"].browse(int(appointment_type_id))
        if not app_type.exists():
            return {}
        app_type.check_access("read")
        invite = request.env["appointment.invite"]._find_identical_config(
            [app_type.id],
            [request.env.user.id] if request.env.user in app_type.staff_user_ids else [],
            [],
        )
        if not invite:
            invite = request.env["appointment.invite"].create(
                {
                    "appointment_type_ids": [(6, 0, [app_type.id])],
                    "staff_user_ids": (
                        [(6, 0, [request.env.user.id])]
                        if request.env.user in app_type.staff_user_ids
                        else []
                    ),
                }
            )
        unique_slots = [
            {
                "id": sl.id,
                "start_datetime": fields.Datetime.to_string(sl.start_datetime),
                "end_datetime": fields.Datetime.to_string(sl.end_datetime),
                "allday": sl.allday,
            }
            for sl in app_type.slot_ids.filtered(
                lambda s: s.slot_type == "unique" and s.start_datetime and s.end_datetime
            )
        ]
        return {
            "id": app_type.id,
            "name": app_type.name,
            "category": app_type.category,
            "appointment_tz": app_type.appointment_tz,
            "user_tz": request.env.user.tz or "UTC",
            "tz_mismatch": bool(app_type.appointment_tz != (request.env.user.tz or "UTC")),
            "appointment_duration": app_type.appointment_duration,
            "book_url": invite.book_url,
            "invite_id": invite.id,
            "slots": unique_slots,
        }

    @http.route(
        "/appointment/appointment_type/search_create_anytime",
        type="jsonrpc",
        auth="user",
    )
    def search_create_anytime(self):
        user = request.env.user
        AppointmentType = request.env["appointment.type"].sudo()
        app_type = AppointmentType.search(
            [
                ("category", "=", "anytime"),
                ("staff_user_ids", "in", [user.id]),
                ("active", "=", True),
            ],
            limit=1,
        )
        if not app_type:
            app_type = AppointmentType.create(
                {
                    "name": _("%(user)s - My Availabilities", user=user.name),
                    "category": "anytime",
                    "schedule_based_on": "users",
                    "staff_user_ids": [(6, 0, [user.id])],
                    "responsible_id": user.id,
                    "appointment_tz": user.tz or "UTC",
                    "appointment_duration": 1.0,
                    "slot_creation_interval": 0.5,
                    "is_published": False,
                }
            )
        return self.get_calendar_slot_editor_info(app_type.id)

    # ------------------------------------------------------------------
    # Internal Parsing & Partner Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_slot_utc(dt_str, fallback_tz):
        if not dt_str:
            return None
        text = str(dt_str).strip().replace("T", " ")
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return datetime.strptime(text[:19], fmt)
            except ValueError:
                continue
        return None

    def _redirect_slot_failed(
        self, app_type, state_code, invite_token, filter_staff_user_ids, filter_resource_ids
    ):
        params = {"state": state_code}
        if invite_token:
            params["invite_token"] = invite_token
        if filter_staff_user_ids:
            params["filter_staff_user_ids"] = filter_staff_user_ids
        if filter_resource_ids:
            params["filter_resource_ids"] = filter_resource_ids
        return request.redirect(f"/appointment/{app_type.id}?{urlencode(params)}")

    def _lock_for_booking(self, app_type, target_records):
        """Lock the selected resources or staff users before capacity checks (R49)."""
        if not target_records:
            return
        app_type.sudo()._lock_for_booking(target_records.sudo())

    def _resolve_or_create_customer(self, name, email, phone):
        Partner = request.env["res.partner"].sudo()
        clean_email = email_normalize(email or "") or (email or "").strip()
        clean_name = (name or "").strip() or clean_email or _("Visitor")
        company_country = request.env.company.country_id
        formatted_phone = (phone or "").strip()
        if formatted_phone:
            try:
                formatted_phone = (
                    phone_validation.phone_format(
                        formatted_phone,
                        company_country.code if company_country else None,
                        company_country.phone_code if company_country else None,
                        force_format="E164",
                        raise_exception=False,
                    )
                    or formatted_phone
                )
            except Exception:
                pass

        if not request.env.user._is_public():
            partner = request.env.user.partner_id.sudo()
            p_email = email_normalize(partner.email or "")
            if p_email and p_email == clean_email:
                if not partner.phone and formatted_phone:
                    partner.write({"phone": formatted_phone})
                    return partner
                if not formatted_phone or partner.phone == formatted_phone:
                    return partner

        return Partner.create(
            {
                "name": clean_name,
                "email": clean_email,
                "phone": formatted_phone or False,
                "lang": request.env.lang,
            }
        )

    def _extract_question_answers(self, app_type, customer, phone_val, kwargs):
        inputs_vals = []
        desc_lines = []
        form_data = request.httprequest.form if hasattr(request, "httprequest") else {}
        for question in app_type.question_ids:
            key = f"question_{question.id}"
            if question.question_type == "checkbox":
                selected_ids = (
                    form_data.getlist(key) if hasattr(form_data, "getlist") else [kwargs.get(key)]
                )
                ans_ids = [int(a) for a in selected_ids if str(a or "").isdigit()]
                answers = question.answer_ids.filtered(lambda a, ids=ans_ids: a.id in ids)
                for ans in answers:
                    inputs_vals.append(
                        {
                            "question_id": question.id,
                            "value_answer_id": ans.id,
                            "appointment_type_id": app_type.id,
                            "partner_id": customer.id,
                        }
                    )
                if answers:
                    desc_lines.append(f"{question.name}: {', '.join(answers.mapped('name'))}")
            elif question.question_type in ("select", "radio"):
                raw = kwargs.get(key)
                if raw and str(raw).isdigit():
                    ans_id = int(raw)
                    ans = question.answer_ids.filtered(lambda a, aid=ans_id: a.id == aid)[:1]
                    if ans:
                        inputs_vals.append(
                            {
                                "question_id": question.id,
                                "value_answer_id": ans.id,
                                "appointment_type_id": app_type.id,
                                "partner_id": customer.id,
                            }
                        )
                        desc_lines.append(f"{question.name}: {ans.name}")
            else:
                text_val = (kwargs.get(key) or "").strip()
                if question.question_type == "phone" and not text_val:
                    text_val = phone_val
                if text_val:
                    inputs_vals.append(
                        {
                            "question_id": question.id,
                            "value_text_box": text_val,
                            "appointment_type_id": app_type.id,
                            "partner_id": customer.id,
                        }
                    )
                    desc_lines.append(f"{question.name}: {text_val}")
        return inputs_vals, desc_lines
