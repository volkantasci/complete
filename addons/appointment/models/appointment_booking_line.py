# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class AppointmentBookingLine(models.Model):
    _name = "appointment.booking.line"
    _description = "Appointment Booking Line"
    _order = "event_start desc, id desc"

    calendar_event_id = fields.Many2one(
        "calendar.event",
        string="Booking Event",
        required=True,
        index=True,
        ondelete="cascade",
    )
    active = fields.Boolean(
        string="Active",
        related="calendar_event_id.active",
        store=True,
        readonly=True,
    )
    event_start = fields.Datetime(
        string="Event Start",
        related="calendar_event_id.start",
        store=True,
        readonly=True,
    )
    event_stop = fields.Datetime(
        string="Event Stop",
        related="calendar_event_id.stop",
        store=True,
        readonly=True,
    )
    appointment_resource_id = fields.Many2one(
        "appointment.resource",
        string="Booked Resource",
        index=True,
        ondelete="cascade",
    )
    appointment_user_id = fields.Many2one(
        "res.users",
        string="Booked Staff User",
        related="calendar_event_id.user_id",
        readonly=True,
    )
    appointment_type_id = fields.Many2one(
        "appointment.type",
        string="Appointment Type",
        related="calendar_event_id.appointment_type_id",
        store=True,
        precompute=True,
        index=True,
        readonly=True,
    )
    capacity_reserved = fields.Integer(
        string="Capacity Reserved",
        required=True,
        default=1,
    )
    capacity_used = fields.Integer(
        string="Capacity Used",
        compute="_compute_capacity_used",
        store=True,
        precompute=True,
    )

    _check_capacity_reserved_non_negative = models.Constraint(
        "CHECK(capacity_reserved >= 0)",
        "Reserved capacity cannot be negative.",
    )

    @api.depends(
        "capacity_reserved",
        "appointment_resource_id",
        "appointment_resource_id.capacity",
        "appointment_resource_id.shareable",
        "appointment_type_id.manage_capacity",
    )
    def _compute_capacity_used(self):
        for line in self:
            if line.capacity_reserved <= 0:
                line.capacity_used = 0
            elif not line.appointment_type_id.manage_capacity:
                line.capacity_used = 1
            elif line.appointment_resource_id and not line.appointment_resource_id.shareable:
                line.capacity_used = line.appointment_resource_id.capacity
            else:
                line.capacity_used = line.capacity_reserved

    @api.constrains("appointment_resource_id", "appointment_type_id")
    def _check_resource_matches_appointment_type(self):
        for line in self:
            if not line.appointment_resource_id or not line.appointment_type_id:
                continue
            if (
                line.appointment_type_id.schedule_based_on == "resources"
                and line.appointment_type_id.resource_ids
                and line.appointment_resource_id not in line.appointment_type_id.resource_ids
            ):
                raise ValidationError(
                    _(
                        'Resource "%(res)s" is not assigned to appointment type "%(app)s".',
                        res=line.appointment_resource_id.display_name,
                        app=line.appointment_type_id.name,
                    )
                )
