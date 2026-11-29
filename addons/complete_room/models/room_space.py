# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import api, fields, models


class CompleteRoomOffice(models.Model):
    _name = "complete.room.office"
    _description = "Meeting Room Office Location"
    _order = "name, id"

    name = fields.Char(required=True)
    code = fields.Char()
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
    )
    address_note = fields.Char(string="Floor / Wing")


class CompleteRoomAmenity(models.Model):
    _name = "complete.room.amenity"
    _description = "Meeting Room Equipment"
    _order = "name, id"

    name = fields.Char(required=True, translate=True)
    color = fields.Integer(default=0)


class CompleteRoomSpace(models.Model):
    _name = "complete.room.space"
    _description = "Bookable Meeting Room"
    _order = "office_id, name, id"

    name = fields.Char(required=True)
    code = fields.Char(string="Short Code")
    active = fields.Boolean(default=True)
    office_id = fields.Many2one(
        comodel_name="complete.room.office",
        string="Office",
        required=True,
    )
    company_id = fields.Many2one(
        related="office_id.company_id",
        store=True,
        readonly=True,
    )
    capacity = fields.Integer(string="Seating Capacity", default=6)
    amenity_ids = fields.Many2many(
        comodel_name="complete.room.amenity",
        string="Equipment",
    )
    color = fields.Integer(default=0)
    notes = fields.Text()
    booking_ids = fields.One2many(
        comodel_name="complete.room.booking",
        inverse_name="room_id",
        string="Bookings",
    )
    is_occupied_now = fields.Boolean(
        string="Occupied Now",
        compute="_compute_live_availability",
    )
    next_booking_start = fields.Datetime(
        string="Next Booking",
        compute="_compute_live_availability",
    )

    @api.depends("booking_ids.state", "booking_ids.start_datetime", "booking_ids.end_datetime")
    def _compute_live_availability(self):
        now = fields.Datetime.now()
        for room in self:
            active_bookings = room.booking_ids.filtered(
                lambda b: b.state in ("booked", "checked_in")
            )
            current = active_bookings.filtered(
                lambda b: b.start_datetime <= now < b.end_datetime
            )
            room.is_occupied_now = bool(current)
            upcoming = active_bookings.filtered(lambda b: b.start_datetime > now).sorted(
                key=lambda b: b.start_datetime
            )
            room.next_booking_start = upcoming[0].start_datetime if upcoming else False

    def action_quick_book(self, title="Ad-hoc Meeting", duration_minutes=30, organizer_id=None):
        """Book this room immediately for duration_minutes starting now."""
        self.ensure_one()
        start = fields.Datetime.now()
        end = start + timedelta(minutes=max(5, int(duration_minutes)))
        return self.env["complete.room.booking"].create(
            {
                "title": title,
                "room_id": self.id,
                "organizer_id": organizer_id or self.env.user.id,
                "start_datetime": start,
                "end_datetime": end,
            }
        )
