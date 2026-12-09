# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import UTC, datetime

from odoo import fields, http
from odoo.addons.web.models.ir_http import IrHttp as WebIrHttp
from odoo.http import Response, request
from odoo.tools import consteq
from odoo.tools.json import json_default, scriptsafe
from werkzeug.exceptions import NotFound

EDITABLE_KIOSK_FIELDS = frozenset({"name", "start_datetime", "stop_datetime"})
DEFAULT_PUBLIC_TITLE = "Public Booking"


def _parse_utc_timestamp(raw_value) -> datetime | None:
    if not raw_value:
        return None
    if isinstance(raw_value, datetime):
        if raw_value.tzinfo is not None:
            return raw_value.astimezone(UTC).replace(tzinfo=None)
        return raw_value
    text = str(raw_value).strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return fields.Datetime.to_datetime(text)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


def _clean_booking_title(raw_title) -> str:
    text = (raw_title or "").strip() if isinstance(raw_title, str) else ""
    return text or DEFAULT_PUBLIC_TITLE


class RoomController(http.Controller):
    def _fetch_room_from_access_token(self, access_token: str):
        if not access_token:
            raise NotFound()
        room = (
            request.env["room.room"]
            .sudo()
            .search([("access_token", "=", access_token)], limit=1)
        )
        if not room or not room.active or not consteq(room.access_token, access_token):
            raise NotFound()
        return room

    def _fetch_booking(self, booking_id: int, access_token: str):
        room = self._fetch_room_from_access_token(access_token)
        booking = (
            request.env["room.booking"]
            .sudo()
            .search([("id", "=", booking_id), ("room_id", "=", room.id)], limit=1)
        )
        if not booking:
            raise NotFound()
        return booking

    @http.route("/room/<string:short_code>/book", type="http", auth="public")
    def room_book_page(self, short_code: str, **kwargs):
        room = (
            request.env["room.room"]
            .sudo()
            .search([("short_code", "=", short_code)], limit=1)
        )
        if not room or not room.active:
            raise NotFound()
        ir_http = request.env["ir.http"]
        session_data = WebIrHttp.get_frontend_session_info(ir_http)
        if hasattr(ir_http, "_get_cached_frontend_translations_hash"):
            active_lang = session_data["bundle_params"]["lang"]
            session_data["translationURL"] = "/website/translations"
            session_data["translation_hash"] = ir_http._get_cached_frontend_translations_hash(
                active_lang
            )
        session_data["bus_info"] = ir_http._get_bus_session_info(with_last_id=True)
        kiosk_props = {
            "roomId": room.id,
            "roomName": room.name,
            "roomDescription": room.description or "",
            "accessToken": room.access_token,
            "bookableBgColor": room.bookable_background_color or "#83c5be",
            "bookedBgColor": room.booked_background_color or "#dd2d4a",
            "backgroundUrl": (
                f"/room/{room.access_token}/background" if room.room_background_image else ""
            ),
        }
        return request.render(
            "room.room_booking",
            {
                "room": room,
                "kiosk_props": kiosk_props,
                "kiosk_props_json": scriptsafe.dumps(kiosk_props),
                "session_info_json": scriptsafe.dumps(session_data, default=json_default),
            },
        )

    @http.route("/room/<string:access_token>/background", type="http", auth="public")
    def room_background_image(self, access_token: str, **kwargs):
        room = self._fetch_room_from_access_token(access_token)
        if not room.room_background_image:
            return Response(b"", status=204)
        stream = request.env["ir.binary"]._get_image_stream_from(room, "room_background_image")
        return stream.get_response()

    @http.route(
        "/room/<string:access_token>/get_existing_bookings",
        type="jsonrpc",
        auth="public",
    )
    def get_existing_bookings(self, access_token: str) -> list[dict]:
        room = self._fetch_room_from_access_token(access_token)
        now = fields.Datetime.now()
        records = (
            request.env["room.booking"]
            .sudo()
            .search(
                [("room_id", "=", room.id), ("stop_datetime", ">", now)],
                order="start_datetime asc, id asc",
            )
        )
        return [
            {
                "id": item.id,
                "name": item.name,
                "organizer_id": (
                    [item.organizer_id.id, item.organizer_id.name]
                    if item.organizer_id
                    else False
                ),
                "start_datetime": fields.Datetime.to_string(item.start_datetime),
                "stop_datetime": fields.Datetime.to_string(item.stop_datetime),
            }
            for item in records
        ]

    @http.route(
        "/room/<string:access_token>/booking/create",
        type="jsonrpc",
        auth="public",
    )
    def create_booking(
        self,
        access_token: str,
        name: str = "",
        start_datetime=None,
        stop_datetime=None,
    ) -> int:
        room = self._fetch_room_from_access_token(access_token)
        booking = (
            request.env["room.booking"]
            .sudo()
            .create(
                {
                    "name": _clean_booking_title(name),
                    "room_id": room.id,
                    "organizer_id": False,
                    "start_datetime": _parse_utc_timestamp(start_datetime),
                    "stop_datetime": _parse_utc_timestamp(stop_datetime),
                }
            )
        )
        return booking.id

    @http.route(
        "/room/<string:access_token>/booking/<int:booking_id>/update",
        type="jsonrpc",
        auth="public",
    )
    def update_booking(self, access_token: str, booking_id: int, **kwargs) -> bool:
        booking = self._fetch_booking(booking_id, access_token)
        updates = {}
        for key in EDITABLE_KIOSK_FIELDS:
            if key not in kwargs:
                continue
            if key == "name":
                updates["name"] = _clean_booking_title(kwargs[key])
            else:
                updates[key] = _parse_utc_timestamp(kwargs[key])
        if updates:
            booking.write(updates)
        return True

    @http.route(
        "/room/<string:access_token>/booking/<int:booking_id>/delete",
        type="jsonrpc",
        auth="public",
    )
    def delete_booking(self, access_token: str, booking_id: int) -> bool:
        booking = self._fetch_booking(booking_id, access_token)
        booking.unlink()
        return True
