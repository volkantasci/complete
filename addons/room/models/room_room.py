# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from uuid import uuid4

from odoo import api, fields, models
from odoo.tools.translate import html_translate

DEFAULT_OPEN_COLOR = "#83c5be"
DEFAULT_BUSY_COLOR = "#dd2d4a"


def _make_short_code(_rec=None) -> str:
    return str(uuid4())[:8]


def _make_access_token(_rec=None) -> str:
    return str(uuid4())


def _serialize_booking_row(booking) -> dict:
    return {
        "id": booking.id,
        "name": booking.name,
        "start_datetime": fields.Datetime.to_string(booking.start_datetime),
        "stop_datetime": fields.Datetime.to_string(booking.stop_datetime),
    }


class MeetingRoom(models.Model):
    _name = "room.room"
    _description = "Meeting Room"
    _inherit = ["mail.thread"]
    _order = "name, id"

    name = fields.Char(
        string="Room Name",
        required=True,
        tracking=2,
    )
    active = fields.Boolean(
        string="Active",
        default=True,
    )
    description = fields.Html(
        string="Amenities",
        translate=html_translate,
        sanitize_overridable=True,
    )
    office_id = fields.Many2one(
        comodel_name="room.office",
        string="Office",
        required=True,
        index=True,
        tracking=3,
    )
    room_properties = fields.Properties(
        string="Properties",
        definition="office_id.room_properties_definition",
        copy=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        related="office_id.company_id",
        store=True,
        readonly=True,
    )
    room_booking_ids = fields.One2many(
        comodel_name="room.booking",
        inverse_name="room_id",
        string="Bookings",
    )
    short_code = fields.Char(
        string="Short Code",
        required=True,
        copy=False,
        tracking=1,
        default=_make_short_code,
    )
    access_token = fields.Char(
        string="Access Token",
        required=True,
        copy=False,
        readonly=True,
        default=_make_access_token,
    )
    is_available = fields.Boolean(
        string="Is Room Currently Available",
        compute="_compute_live_availability",
    )
    next_booking_start = fields.Datetime(
        string="Next Booking Start",
        compute="_compute_live_availability",
    )
    active_booking_stop = fields.Datetime(
        string="Current Booking End",
        compute="_compute_live_availability",
    )
    room_booking_url = fields.Char(
        string="Room Link",
        compute="_compute_room_booking_url",
    )
    bookable_background_color = fields.Char(
        string="Available Background Color",
        default=DEFAULT_OPEN_COLOR,
    )
    booked_background_color = fields.Char(
        string="Booked Background Color",
        default=DEFAULT_BUSY_COLOR,
    )
    room_background_image = fields.Image(
        string="Background Image",
    )

    _uniq_access_token = models.Constraint(
        "UNIQUE(access_token)",
        "Each meeting room must have a unique access token.",
    )
    _uniq_short_code = models.Constraint(
        "UNIQUE(short_code)",
        "This short code is already assigned to another meeting room.",
    )

    @api.depends("name", "office_id.name")
    def _compute_display_name(self) -> None:
        for room in self:
            pieces = [val for val in (room.office_id.name, room.name) if val]
            room.display_name = " - ".join(pieces)

    @api.depends("short_code")
    def _compute_room_booking_url(self) -> None:
        for room in self:
            if room.short_code:
                room.room_booking_url = f"{room.get_base_url()}/room/{room.short_code}/book"
            else:
                room.room_booking_url = False

    @api.depends("room_booking_ids.start_datetime", "room_booking_ids.stop_datetime")
    def _compute_live_availability(self) -> None:
        now = fields.Datetime.now()
        persisted = self.filtered("id")
        for draft_room in self - persisted:
            draft_room.is_available = True
            draft_room.next_booking_start = False
            draft_room.active_booking_stop = False
        if not persisted:
            return
        Booking = self.env["room.booking"].sudo()
        ongoing = Booking.search(
            [
                ("room_id", "in", persisted.ids),
                ("start_datetime", "<=", now),
                ("stop_datetime", ">=", now),
            ],
            order="stop_datetime asc",
        )
        busy_until = {}
        for item in ongoing:
            busy_until.setdefault(item.room_id.id, item.stop_datetime)
        upcoming_groups = Booking._read_group(
            domain=[
                ("room_id", "in", persisted.ids),
                ("start_datetime", ">", now),
            ],
            groupby=["room_id"],
            aggregates=["start_datetime:min"],
        )
        next_starts = {room.id: earliest for room, earliest in upcoming_groups}
        for room in persisted:
            stop_dt = busy_until.get(room.id, False)
            room.is_available = not bool(stop_dt)
            room.active_booking_stop = stop_dt
            room.next_booking_start = next_starts.get(room.id, False)

    def write(self, vals: dict) -> bool:
        saved = super().write(vals)
        self._notify_booking_view("reload")
        return saved

    def action_open_booking_view(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": self.room_booking_url,
            "target": "new",
        }

    def action_view_bookings(self) -> dict:
        ctx = dict(self.env.context)
        if len(self) == 1:
            ctx["default_room_id"] = self.id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Bookings"),
            "res_model": "room.booking",
            "view_mode": "calendar,gantt,kanban,list,form",
            "domain": [("room_id", "in", self.ids)],
            "context": ctx,
        }

    def _notify_booking_view(
        self, method: str, bookings=False, serialized: list[dict] | None = None
    ) -> None:
        bus = self.env["bus.bus"].sudo()
        for room in self:
            channel = f"room_booking#{room.access_token}"
            if method == "reload":
                bus._sendone(channel, f"room#{room.id}/reload", room.room_booking_url)
            elif method in ("create", "delete", "update"):
                rows = (
                    serialized
                    if serialized is not None
                    else [_serialize_booking_row(item) for item in (bookings or ())]
                )
                if rows:
                    bus._sendone(channel, f"room#{room.id}/booking/{method}", rows)
