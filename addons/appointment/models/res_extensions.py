# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    upcoming_appointment_ids = fields.Many2many(
        "calendar.event",
        string="Upcoming Appointments",
        compute="_compute_upcoming_appointment_ids",
    )

    def _compute_upcoming_appointment_ids(self):
        now = fields.Datetime.now()
        Event = self.env["calendar.event"].sudo()
        for partner in self:
            partner.upcoming_appointment_ids = Event.search(
                [
                    ("active", "=", True),
                    ("appointment_type_id", "!=", False),
                    ("appointment_status", "in", ("request", "booked", "attended")),
                    ("stop", ">=", now),
                    "|",
                    ("appointment_booker_id", "=", partner.id),
                    ("partner_ids", "in", [partner.id]),
                ],
                order="start asc",
                limit=20,
            )

    def calendar_verify_availability(self, date_start, date_end, appointment_type=None):
        """Return True iff every partner in ``self`` is free over ``[date_start, date_end)``."""
        if not self:
            return True
        if appointment_type:
            users = self.env["res.users"].sudo().search([("partner_id", "in", self.ids)])
            if users:
                return all(
                    appointment_type._slot_availability_is_user_available(
                        usr, date_start, date_end, asked_capacity=1
                    )
                    for usr in users
                )
        events = (
            self.env["calendar.event"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("show_as", "=", "busy"),
                    ("partner_ids", "in", self.ids),
                    ("start", "<", date_end),
                    ("stop", ">", date_start),
                ]
            )
        )
        if not events:
            return True
        for partner in self:
            p_events = events.filtered(lambda e, p=partner: p in e.partner_ids)
            if not p_events:
                continue
            declined = set(
                self.env["calendar.attendee"]
                .sudo()
                .search(
                    [
                        ("event_id", "in", p_events.ids),
                        ("partner_id", "=", partner.id),
                        ("state", "=", "declined"),
                    ]
                )
                .mapped("event_id")
                .ids
            )
            if any(ev.id not in declined for ev in p_events):
                return False
        return True


class ResUsers(models.Model):
    _inherit = "res.users"

    appointment_type_ids = fields.Many2many(
        "appointment.type",
        "appointment_type_res_users_rel",
        "res_users_id",
        "appointment_type_id",
        string="Appointment Types",
    )

    def unlink(self):
        self._unlink_related_appointment_leaves()
        return super().unlink()

    def _unlink_related_appointment_leaves(self):
        if not self:
            return
        leaves = (
            self.env["appointment.leave"]
            .sudo()
            .search(
                [
                    ("leave_type", "=", "users"),
                    ("user_ids", "in", self.ids),
                ]
            )
        )
        deleting = set(self.ids)
        leaves_to_remove = leaves.filtered(
            lambda lv: lv.user_ids and set(lv.user_ids.ids).issubset(deleting)
        )
        if leaves_to_remove:
            leaves_to_remove.unlink()


class RatingRating(models.Model):
    _inherit = "rating.rating"

    appointment_schedule_based_on = fields.Selection(
        [("users", "Users"), ("resources", "Resources")],
        string="Appointment Schedule Mode",
        compute="_compute_appointment_rating_info",
    )
    appointment_resource_ids = fields.Many2many(
        "appointment.resource",
        string="Booked Resources",
        compute="_compute_appointment_rating_info",
        search="_search_appointment_resource_ids",
    )

    def _compute_appointment_rating_info(self):
        Event = self.env["calendar.event"].sudo()
        event_ids = [r.res_id for r in self if r.res_model == "calendar.event" and r.res_id]
        events_by_id = {ev.id: ev for ev in Event.browse(event_ids).exists()}
        for rating in self:
            ev = events_by_id.get(rating.res_id) if rating.res_model == "calendar.event" else None
            if ev and ev.appointment_type_id:
                rating.appointment_schedule_based_on = ev.appointment_type_id.schedule_based_on
                rating.appointment_resource_ids = ev.appointment_resource_ids
            else:
                rating.appointment_schedule_based_on = False
                rating.appointment_resource_ids = False

    def _search_appointment_resource_ids(self, operator, value):
        events = (
            self.env["calendar.event"]
            .sudo()
            .search(
                [
                    ("appointment_resource_ids", operator, value),
                ]
            )
        )
        return [("res_model", "=", "calendar.event"), ("res_id", "in", events.ids)]


class DigestDigest(models.Model):
    _inherit = "digest.digest"

    kpi_nbr_of_online_appointment = fields.Boolean(string="Booked Appointments")
    kpi_nbr_of_online_appointment_value = fields.Integer(
        string="Booked Appointments Value",
        compute="_compute_kpi_nbr_of_online_appointment_value",
    )

    def _compute_kpi_nbr_of_online_appointment_value(self):
        self._raise_if_not_member_of("appointment.group_appointment_manager")
        self._calculate_kpi(
            "calendar.event",
            "kpi_nbr_of_online_appointment_value",
            date_field="create_date",
            additional_domain=[("appointment_type_id", "!=", False)],
            is_cross_company=True,
        )

    def _compute_kpis_actions(self, company, user):
        res = super()._compute_kpis_actions(company, user)
        action = self.env.ref(
            "appointment.calendar_event_action_view_bookings_reporting",
            raise_if_not_found=False,
        )
        if action:
            res["kpi_nbr_of_online_appointment"] = f"odoo/action-{action.id}"
        return res
