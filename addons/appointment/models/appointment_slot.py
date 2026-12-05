# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

WEEKDAY_SELECTION = [
    ("1", "Monday"),
    ("2", "Tuesday"),
    ("3", "Wednesday"),
    ("4", "Thursday"),
    ("5", "Friday"),
    ("6", "Saturday"),
    ("7", "Sunday"),
]


class AppointmentSlot(models.Model):
    _name = "appointment.slot"
    _description = "Appointment Slot"
    _order = "weekday, start_hour, start_datetime, end_datetime"

    appointment_type_id = fields.Many2one(
        "appointment.type",
        string="Appointment Type",
        required=True,
        index=True,
        ondelete="cascade",
    )
    schedule_based_on = fields.Selection(
        related="appointment_type_id.schedule_based_on",
        string="Schedule Mode",
    )
    slot_type = fields.Selection(
        [("recurring", "Regular"), ("unique", "One Shot")],
        string="Slot Kind",
        compute="_compute_slot_type",
        store=True,
        precompute=True,
    )
    allday = fields.Boolean(string="All day", default=False)
    restrict_to_user_ids = fields.Many2many(
        "res.users",
        string="Restrict to Users",
    )
    restrict_to_resource_ids = fields.Many2many(
        "appointment.resource",
        string="Restrict to Resources",
    )
    weekday = fields.Selection(
        WEEKDAY_SELECTION,
        string="Every",
        required=True,
        default="1",
    )
    start_hour = fields.Float(string="From", required=True, default=8.0)
    end_hour = fields.Float(
        string="To",
        compute="_compute_end_hour",
        readonly=False,
        store=True,
        required=True,
        default=17.0,
    )
    start_datetime = fields.Datetime(string="Start Datetime")
    end_datetime = fields.Datetime(string="End Datetime")
    duration = fields.Float(string="Slot Duration", compute="_compute_duration")

    _check_recurring_hours = models.Constraint(
        "CHECK(slot_type != 'recurring' OR (start_hour >= 0 AND start_hour < 24 "
        "AND (end_hour = 0 OR (end_hour >= start_hour AND end_hour < 24))))",
        "Recurring slot hours must be within 00:00-24:00 with end time after start time.",
    )
    _check_unique_datetimes = models.Constraint(
        "CHECK(slot_type != 'unique' OR (start_datetime IS NOT NULL "
        "AND end_datetime IS NOT NULL AND start_datetime <= end_datetime))",
        "Flexible slots require valid start and end datetimes with start before end.",
    )

    @api.depends("appointment_type_id.category")
    def _compute_slot_type(self):
        for slot in self:
            slot.slot_type = (
                "unique" if slot.appointment_type_id.category == "custom" else "recurring"
            )

    @api.depends("start_hour", "appointment_type_id.appointment_duration")
    def _compute_end_hour(self):
        for slot in self:
            if slot.end_hour is False or slot.end_hour is None:
                dur = slot.appointment_type_id.appointment_duration or 1.0
                target = slot.start_hour + dur
                slot.end_hour = 0.0 if target >= 24.0 else target

    @api.depends("start_datetime", "end_datetime", "allday", "start_hour", "end_hour", "slot_type")
    def _compute_duration(self):
        for slot in self:
            if slot.slot_type == "unique" and slot.start_datetime and slot.end_datetime:
                delta = slot.end_datetime - slot.start_datetime
                hours = delta.total_seconds() / 3600.0
                if slot.allday:
                    hours += 24.0
                slot.duration = max(hours, 0.0)
            else:
                end_24 = self._convert_end_hour_24_format(slot.end_hour)
                slot.duration = max(end_24 - slot.start_hour, 0.0)

    @staticmethod
    def _convert_end_hour_24_format(end_hour):
        return 24.0 if end_hour == 0.0 else float(end_hour)

    @api.constrains("slot_type", "start_hour", "end_hour", "appointment_type_id")
    def _check_recurring_slot_length(self):
        for slot in self:
            if slot.slot_type != "recurring":
                continue
            end_24 = self._convert_end_hour_24_format(slot.end_hour)
            if slot.start_hour < 0 or slot.start_hour >= 24:
                raise ValidationError(_("Slot start hour must be between 00:00 and 23:59."))
            if slot.end_hour < 0 or slot.end_hour >= 24:
                raise ValidationError(
                    _("Slot end hour must be between 00:00 and 23:59 (00:00 = midnight).")
                )
            if end_24 < slot.start_hour:
                raise ValidationError(_("Slot end time cannot be earlier than start time."))
            min_dur = slot.appointment_type_id.appointment_duration or 0.0
            if min_dur > 0 and (end_24 - slot.start_hour) + 1e-6 < min_dur:
                raise ValidationError(
                    _(
                        "The slot length (%(length).2fh) cannot be shorter "
                        "than the appointment duration (%(dur).2fh).",
                        length=end_24 - slot.start_hour,
                        dur=min_dur,
                    )
                )

    @api.constrains("slot_type", "start_datetime", "end_datetime")
    def _check_unique_slot_bounds(self):
        for slot in self:
            if slot.slot_type != "unique":
                continue
            if not slot.start_datetime or not slot.end_datetime:
                raise ValidationError(_("Flexible slots require both a start and end date/time."))
            if slot.start_datetime > slot.end_datetime:
                raise ValidationError(
                    _("Flexible slot end date/time must be after start date/time.")
                )

    def action_clone_last_slot(self):
        self.ensure_one()
        if self.slot_type == "unique" and self.start_datetime and self.end_datetime:
            delta = self.end_datetime - self.start_datetime
            self.copy(
                {
                    "start_datetime": self.end_datetime,
                    "end_datetime": self.end_datetime + delta,
                }
            )
        else:
            next_day = str((int(self.weekday) % 7) + 1)
            self.copy({"weekday": next_day})

    def action_clone_last_day_slots(self):
        self.ensure_one()
        if self.slot_type == "unique" and self.start_datetime:
            target_day = self.start_datetime.date()
            day_slots = self.appointment_type_id.slot_ids.filtered(
                lambda s: (
                    s.slot_type == "unique"
                    and s.start_datetime
                    and s.start_datetime.date() == target_day
                )
            )
            for s in day_slots:
                s.copy(
                    {
                        "start_datetime": s.start_datetime + timedelta(days=1),
                        "end_datetime": s.end_datetime + timedelta(days=1),
                    }
                )
        else:
            next_day = str((int(self.weekday) % 7) + 1)
            day_slots = self.appointment_type_id.slot_ids.filtered(
                lambda s: s.slot_type == "recurring" and s.weekday == self.weekday
            )
            for s in day_slots:
                s.copy({"weekday": next_day})

    @api.autovacuum
    def _gc_past_slots(self):
        params = self.env["ir.config_parameter"].sudo()
        if not params.get_bool("appointment.unique_slot_gc_enabled", False):
            return
        gc_days = params.get_int("appointment.unique_slot_gc_days", 7)
        keep_count = params.get_int("appointment.unique_slot_gc_keep_count", 40)
        cutoff = fields.Datetime.now() - timedelta(days=gc_days)
        expired = self.search(
            [
                ("slot_type", "=", "unique"),
                ("end_datetime", "<", cutoff),
            ],
            order="end_datetime desc",
        )
        to_delete = self.browse()
        for app_type in expired.mapped("appointment_type_id"):
            all_type_slots = self.search(
                [("appointment_type_id", "=", app_type.id), ("slot_type", "=", "unique")],
                order="end_datetime desc, id desc",
            )
            keep_ids = set(all_type_slots[:keep_count].ids)
            to_delete |= expired.filtered(
                lambda s, at=app_type, kids=keep_ids: (
                    s.appointment_type_id == at and s.id not in kids
                )
            )
        if to_delete:
            to_delete.unlink()
