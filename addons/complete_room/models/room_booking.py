# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class CompleteRoomBooking(models.Model):
    _name = "complete.room.booking"
    _description = "Meeting Room Reservation"
    _inherit = ["mail.thread"]
    _order = "start_datetime desc, id desc"
    _rec_name = "title"

    title = fields.Char(string="Meeting Subject", required=True, tracking=True)
    room_id = fields.Many2one(
        comodel_name="complete.room.space",
        string="Room",
        required=True,
        index=True,
        tracking=True,
    )
    office_id = fields.Many2one(
        related="room_id.office_id",
        store=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        related="room_id.company_id",
        store=True,
        readonly=True,
    )
    organizer_id = fields.Many2one(
        comodel_name="res.users",
        string="Organizer",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    attendee_ids = fields.Many2many(
        comodel_name="res.partner",
        string="Participants",
    )
    start_datetime = fields.Datetime(string="Starts At", required=True, index=True, tracking=True)
    end_datetime = fields.Datetime(string="Ends At", required=True, index=True, tracking=True)
    duration_minutes = fields.Integer(
        string="Duration (min)",
        compute="_compute_duration_minutes",
        store=True,
    )
    state = fields.Selection(
        selection=[
            ("booked", "Reserved"),
            ("checked_in", "In Progress"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        default="booked",
        required=True,
        readonly=True,
        tracking=True,
    )
    sync_calendar = fields.Boolean(string="Sync to Calendar", default=True)
    calendar_event_id = fields.Many2one(
        comodel_name="calendar.event",
        string="Calendar Event",
        readonly=True,
        copy=False,
    )
    notes = fields.Text()

    @api.depends("start_datetime", "end_datetime")
    def _compute_duration_minutes(self):
        for rec in self:
            if rec.start_datetime and rec.end_datetime and rec.end_datetime > rec.start_datetime:
                delta = rec.end_datetime - rec.start_datetime
                rec.duration_minutes = int(delta.total_seconds() // 60)
            else:
                rec.duration_minutes = 0

    @api.constrains("room_id", "start_datetime", "end_datetime", "state")
    def _check_slot_conflicts(self):
        for rec in self:
            if rec.state in ("cancelled", "completed"):
                continue
            if not rec.start_datetime or not rec.end_datetime:
                continue
            if rec.end_datetime <= rec.start_datetime:
                raise ValidationError(self.env._("End time must be strictly after start time."))
            clash = self.search(
                [
                    ("id", "!=", rec.id),
                    ("room_id", "=", rec.room_id.id),
                    ("state", "in", ("booked", "checked_in")),
                    ("start_datetime", "<", rec.end_datetime),
                    ("end_datetime", ">", rec.start_datetime),
                ],
                limit=1,
            )
            if clash:
                raise ValidationError(
                    self.env._(
                        "Room '%(room)s' is already reserved by '%(other)s' during this slot.",
                        room=rec.room_id.name,
                        other=clash.title,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.sync_calendar and not rec.calendar_event_id:
                partner_ids = list(
                    set(rec.attendee_ids.ids + [rec.organizer_id.partner_id.id])
                )
                event = self.env["calendar.event"].create(
                    {
                        "name": f"[{rec.room_id.name}] {rec.title}",
                        "start": rec.start_datetime,
                        "stop": rec.end_datetime,
                        "location": f"{rec.office_id.name} / {rec.room_id.name}",
                        "user_id": rec.organizer_id.id,
                        "partner_ids": [(6, 0, partner_ids)],
                    }
                )
                rec.calendar_event_id = event.id
        return records

    def action_check_in(self):
        for rec in self:
            if rec.state != "booked":
                raise UserError(self.env._("Only reserved bookings can be checked in."))
            rec.write({"state": "checked_in"})
        return True

    def action_release_early(self):
        now = fields.Datetime.now()
        for rec in self:
            if rec.state not in ("booked", "checked_in"):
                raise UserError(self.env._("Only active reservations can be released."))
            vals = {"state": "completed"}
            if rec.start_datetime < now < rec.end_datetime:
                vals["end_datetime"] = now
            rec.write(vals)
        return True

    def action_cancel(self):
        for rec in self:
            if rec.state == "completed":
                raise UserError(self.env._("Completed reservations cannot be cancelled."))
            rec.write({"state": "cancelled"})
            if rec.calendar_event_id:
                rec.calendar_event_id.sudo().unlink()
        return True
