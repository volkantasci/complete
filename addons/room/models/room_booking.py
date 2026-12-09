# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from collections import defaultdict

from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import format_datetime

from .room_room import _serialize_booking_row

SYNCED_BOOKING_FIELDS = frozenset({"name", "start_datetime", "stop_datetime"})


class MeetingRoomBooking(models.Model):
    _name = "room.booking"
    _description = "Meeting Room Booking"
    _inherit = ["mail.thread"]
    _order = "start_datetime desc, id"

    name = fields.Char(
        string="Booking Name",
        required=True,
        tracking=True,
    )
    room_id = fields.Many2one(
        comodel_name="room.room",
        string="Room",
        required=True,
        index=True,
        ondelete="cascade",
        tracking=True,
        group_expand="_read_group_room_id",
    )
    start_datetime = fields.Datetime(
        string="Start Datetime",
        required=True,
        tracking=True,
    )
    stop_datetime = fields.Datetime(
        string="End Datetime",
        required=True,
        tracking=True,
    )
    organizer_id = fields.Many2one(
        comodel_name="res.users",
        string="Organizer",
        default=lambda self: self.env.user if self.env.user._is_internal() else False,
        tracking=True,
    )
    office_id = fields.Many2one(
        comodel_name="room.office",
        string="Office",
        related="room_id.office_id",
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        related="room_id.company_id",
        store=True,
        readonly=True,
    )

    @api.model
    def _read_group_room_id(self, rooms, domain):
        if not self.env.context.get("room_booking_gantt_show_all_rooms"):
            return rooms
        all_rooms = self.env["room.room"].search([], order="office_id, name, id")
        return all_rooms.sorted(
            key=lambda r: ((r.office_id.name or "").lower(), (r.name or "").lower(), r.id)
        )

    @api.constrains("start_datetime", "stop_datetime")
    def _check_date_boundaries(self) -> None:
        for booking in self:
            if booking.start_datetime and booking.stop_datetime:
                if booking.start_datetime >= booking.stop_datetime:
                    raise ValidationError(
                        self.env._(
                            "The booking start time must be strictly earlier than its end time."
                        )
                    )

    @api.constrains("room_id", "start_datetime", "stop_datetime")
    def _check_unique_slot(self) -> None:
        Booking = self.env["room.booking"].sudo()
        for booking in self:
            if not (booking.room_id and booking.start_datetime and booking.stop_datetime):
                continue
            clash = Booking.search(
                [
                    ("id", "!=", booking.id),
                    ("room_id", "=", booking.room_id.id),
                    ("start_datetime", "<", booking.stop_datetime),
                    ("stop_datetime", ">", booking.start_datetime),
                ],
                limit=1,
            )
            if clash:
                raise ValidationError(
                    self.env._(
                        "Room '%(room)s' is already occupied from %(start)s to %(stop)s.",
                        room=booking.room_id.name,
                        start=format_datetime(self.env, clash.start_datetime),
                        stop=format_datetime(self.env, clash.stop_datetime),
                    )
                )

    def _broadcast_by_room(self, method: str) -> None:
        grouped = defaultdict(lambda: self.env["room.booking"])
        for booking in self:
            grouped[booking.room_id] |= booking
        for room, batch in grouped.items():
            room._notify_booking_view(method, bookings=batch)

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        created = super().create(vals_list)
        created._broadcast_by_room("create")
        return created

    def write(self, vals: dict) -> bool:
        previous_rooms = {rec.id: rec.room_id for rec in self} if "room_id" in vals else {}
        saved = super().write(vals)
        if "room_id" in vals:
            removed = defaultdict(list)
            added = defaultdict(lambda: self.env["room.booking"])
            stayed = self.env["room.booking"]
            for rec in self:
                old_room = previous_rooms[rec.id]
                if old_room != rec.room_id:
                    removed[old_room].append(_serialize_booking_row(rec))
                    added[rec.room_id] |= rec
                else:
                    stayed |= rec
            for old_room, payload in removed.items():
                old_room._notify_booking_view("delete", serialized=payload)
            for new_room, batch in added.items():
                new_room._notify_booking_view("create", bookings=batch)
            if stayed and SYNCED_BOOKING_FIELDS.intersection(vals):
                stayed._broadcast_by_room("update")
        elif SYNCED_BOOKING_FIELDS.intersection(vals):
            self._broadcast_by_room("update")
        return saved

    def unlink(self) -> bool:
        removed = defaultdict(list)
        for rec in self:
            removed[rec.room_id].append(_serialize_booking_row(rec))
        result = super().unlink()
        for room, payload in removed.items():
            room._notify_booking_view("delete", serialized=payload)
        return result

    @api.model
    def get_empty_list_help(self, help_message) -> Markup:
        content = super().get_empty_list_help(help_message) or Markup("")
        is_manager = self.env.user.has_group("room.group_room_manager")
        if is_manager and not self.env["room.room"].search_count([]):
            cta_label = self.env._("Create a Room")
            cta = Markup(
                '<a class="btn btn-outline-primary mt-3"'
                ' href="/odoo/rooms/meeting-rooms/new">%s</a>'
            ) % cta_label
            return Markup(content) + cta
        return content
