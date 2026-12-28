# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import calendar as py_calendar
import random
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.addons.base.models.res_partner import _tz_get
from odoo.exceptions import ValidationError
from odoo.tools import SQL

SCHEDULE_CATEGORY_SELECTION = [
    ("recurring", "Weekly Schedule"),
    ("punctual", "Date-limited"),
    ("custom", "Flexible Schedule"),
    ("anytime", "Calendar Link"),
]


class AppointmentType(models.Model):
    _name = "appointment.type"
    _description = "Appointment Type"
    _inherit = ["rating.parent.mixin", "image.mixin", "mail.thread", "mail.activity.mixin"]
    _mail_post_access = "read"
    _order = "sequence, id"

    def _default_appointment_tz(self):
        return self.env.user.tz or "UTC"

    def _default_booked_mail_template(self):
        return self.env.ref(
            "appointment.attendee_invitation_mail_template",
            raise_if_not_found=False,
        )

    def _default_canceled_mail_template(self):
        return self.env.ref(
            "appointment.appointment_canceled_mail_template",
            raise_if_not_found=False,
        )

    def _default_question_ids(self):
        return self.env["appointment.question"].search(
            [
                ("is_default", "=", True),
                ("active", "=", True),
            ]
        )

    def _default_reminder_ids(self):
        alarm = self.env.ref("calendar.alarm_mail_1_day", raise_if_not_found=False)
        return alarm if alarm else self.env["calendar.alarm"]

    def _default_staff_user_ids(self):
        return self.env.user

    sequence = fields.Integer(string="Sequence", default=10)
    name = fields.Char(string="Appointment Title", required=True, translate=True)
    active = fields.Boolean(string="Active", default=True)
    appointment_duration = fields.Float(
        string="Duration",
        required=True,
        default=1.0,
    )
    appointment_duration_formatted = fields.Char(
        string="Formatted Duration",
        compute="_compute_duration_label",
    )
    appointment_tz = fields.Selection(
        selection=_tz_get,
        string="Timezone",
        required=True,
        default=_default_appointment_tz,
    )
    auto_confirm = fields.Boolean(
        string="Auto Confirm",
        default=True,
        help="Automatically confirm new bookings while usage remains within the threshold.",
    )
    manual_confirmation_percentage = fields.Float(
        string="Capacity Percentage",
        default=1.0,
        help="Share of total capacity up to which bookings are auto-confirmed (0 to 1).",
    )
    is_always_confirm = fields.Boolean(
        string="Always Auto-Confirmed",
        compute="_compute_always_confirmed",
    )
    location_id = fields.Many2one("res.partner", string="Location")
    location = fields.Char(
        string="Location Address",
        related="location_id.contact_address_inline",
        readonly=True,
    )
    event_videocall_source = fields.Selection(
        [("discuss", "Odoo Discuss")],
        string="Video Link",
        default="discuss",
    )
    allow_guests = fields.Boolean(
        string="Allow guests",
        default=False,
        help="Let visitors invite additional guests when booking or managing their appointment.",
    )
    manage_capacity = fields.Boolean(
        string="Group Bookings",
        default=False,
        help="Track attendee counts against total resource or staff capacity.",
    )
    max_bookings = fields.Integer(
        string="Simultaneous Bookings",
        compute="_compute_simultaneous_limit",
        readonly=False,
        store=True,
        default=1,
    )
    user_capacity = fields.Integer(
        string="Attendees per Slot",
        default=1,
    )
    responsible_id = fields.Many2one(
        "res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        domain=lambda self: [
            ("group_ids", "in", self.env.ref("appointment.group_appointment_user").ids)
        ],
    )
    start_datetime = fields.Datetime(string="Booking Start Date")
    end_datetime = fields.Datetime(string="Booking End Date")
    booked_mail_template_id = fields.Many2one(
        comodel_name="mail.template",
        string="Booking Email",
        domain="[('model', '=', 'calendar.attendee')]",
        default=_default_booked_mail_template,
        ondelete="restrict",
    )
    canceled_mail_template_id = fields.Many2one(
        comodel_name="mail.template",
        string="Cancellation Email",
        domain="[('model', '=', 'calendar.event')]",
        default=_default_canceled_mail_template,
        ondelete="restrict",
    )
    feedback_mail_template_id = fields.Many2one(
        comodel_name="mail.template",
        string="Feedback Email",
        domain="[('model', '=', 'calendar.event')]",
        ondelete="restrict",
    )
    is_auto_assign = fields.Boolean(string="Assign Automatically", default=True)
    is_date_first = fields.Boolean(string="Start With Date", default=False)
    assignment_method = fields.Selection(
        selection=[("auto", "Automatically"), ("manual", "By visitor")],
        string="Assign",
        compute="_compute_assignment_mode",
        inverse="_inverse_assignment_mode",
    )
    select_first = fields.Selection(
        selection=[("date", "Date"), ("user_resource", "User / Resource")],
        string="Starts with",
        compute="_compute_first_step_mode",
        inverse="_inverse_first_step_mode",
    )
    category = fields.Selection(
        selection=SCHEDULE_CATEGORY_SELECTION,
        string="Category",
        default="recurring",
        required=True,
    )
    category_slot_scheduling = fields.Selection(
        selection=[("weekly", "Repeats Weekly"), ("flexible", "Does not repeat")],
        string="Schedule",
        compute="_compute_schedule_ui_modes",
        inverse="_inverse_schedule_slot_mode",
    )
    category_time_display = fields.Selection(
        selection=[
            ("recurring_fields", "Within the next"),
            ("punctual_fields", "On specific dates"),
        ],
        string="Allow Bookings",
        compute="_compute_schedule_ui_modes",
        inverse="_inverse_schedule_window_mode",
    )
    country_ids = fields.Many2many(
        "res.country",
        "appointment_type_country_rel",
        "appointment_type_id",
        "country_id",
        string="Allowed Countries",
    )
    message_intro = fields.Html(
        string="Introduction Page",
        translate=True,
        sanitize_attributes=False,
    )
    message_confirmation = fields.Html(
        string="Confirmation Page",
        translate=True,
    )
    hide_duration = fields.Boolean(string="Hide Duration", default=False)
    hide_timezone = fields.Boolean(string="Hide Time Zone", default=True)
    show_avatars = fields.Boolean(
        string="Display pictures",
        compute="_compute_default_show_avatars",
        readonly=False,
        store=True,
    )
    min_cancellation_hours = fields.Float(
        string="Cancellation",
        required=True,
        default=1.0,
    )
    min_schedule_hours = fields.Float(
        string="Minimum Notice Hours",
        required=True,
        default=1.0,
    )
    max_schedule_days = fields.Integer(
        string="Maximum Schedule Days",
        required=True,
        default=15,
    )
    question_ids = fields.Many2many(
        "appointment.question",
        "appointment_type_appointment_question_rel",
        "appointment_type_id",
        "appointment_question_id",
        string="Questions",
        default=_default_question_ids,
    )
    reminder_ids = fields.Many2many(
        comodel_name="calendar.alarm",
        relation="appointment_type_calendar_alarm_rel",
        column1="appointment_type_id",
        column2="calendar_alarm_id",
        string="Reminders",
        default=_default_reminder_ids,
    )
    schedule_based_on = fields.Selection(
        [("users", "Users"), ("resources", "Resources")],
        string="Book",
        required=True,
        default="users",
    )
    slot_ids = fields.One2many(
        "appointment.slot",
        "appointment_type_id",
        string="Availabilities",
        copy=True,
    )
    slot_count = fields.Integer(
        string="Time Slots Count",
        compute="_compute_slot_total",
    )
    slot_creation_interval = fields.Float(
        string="Create slot every",
        default=1.0,
    )
    slot_interval_capacity = fields.Integer(
        string="Max slot capacity",
        compute="_compute_congestion_cap",
        readonly=False,
        store=True,
        default=0,
    )
    slot_creation_mode = fields.Selection(
        selection=[("single", "One by one"), ("split", "Split into slots")],
        string="Slot Creation Mode",
        store=False,
        default="single",
    )
    slot_duration = fields.Float(
        string="Quick Slot Duration",
        store=False,
        default=1.0,
    )
    user_can_manage_slots = fields.Boolean(
        string="Can Manage Slots",
        compute="_compute_slot_manage_right",
    )
    staff_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="appointment_type_res_users_rel",
        column1="appointment_type_id",
        column2="res_users_id",
        string="Users",
        default=_default_staff_user_ids,
        domain="[('share', '=', False)]",
        tracking=True,
    )
    staff_user_count = fields.Integer(
        string="Staff Count",
        compute="_compute_assigned_staff_count",
    )
    resource_ids = fields.Many2many(
        comodel_name="appointment.resource",
        relation="appointment_type_appointment_resource_rel",
        column1="appointment_type_id",
        column2="appointment_resource_id",
        string="Resources",
        tracking=True,
    )
    resource_count = fields.Integer(
        string="Resources Count",
        compute="_compute_assigned_resource_count",
    )
    resource_total_capacity = fields.Integer(
        string="Total Resource Capacity",
        compute="_compute_total_resource_seats",
    )
    first_resource_label = fields.Char(
        string="Primary Resource Label",
        compute="_compute_first_resource_preview",
    )
    first_resource_initial = fields.Char(
        string="Primary Resource Initial",
        compute="_compute_first_resource_preview",
    )
    first_resource_color = fields.Integer(
        string="Primary Resource Color",
        compute="_compute_first_resource_preview",
    )
    extra_resource_count = fields.Integer(
        string="Additional Resource Count",
        compute="_compute_first_resource_preview",
    )
    meeting_ids = fields.One2many(
        "calendar.event",
        "appointment_type_id",
        string="Bookings",
    )
    appointment_count = fields.Integer(
        string="Total Bookings",
        compute="_compute_booking_stats",
    )
    appointment_count_request = fields.Integer(
        string="To Confirm Count",
        compute="_compute_booking_stats",
    )
    appointment_count_upcoming = fields.Integer(
        string="Upcoming Count",
        compute="_compute_booking_stats",
    )
    appointment_invite_ids = fields.Many2many(
        comodel_name="appointment.invite",
        relation="appointment_invite_appointment_type_rel",
        column1="appointment_type_id",
        column2="appointment_invite_id",
        string="Shared Links",
    )
    appointment_invite_count = fields.Integer(
        string="Shared Links Count",
        compute="_compute_invite_total",
    )
    appointment_leave_ids = fields.Many2many(
        comodel_name="appointment.leave",
        string="Closing Days",
        compute="_compute_closing_day_links",
    )
    appointment_leave_count = fields.Integer(
        string="Closing Days Count",
        compute="_compute_closing_day_links",
    )
    is_published = fields.Boolean(string="Published", default=False)
    connectors_displayed = fields.Boolean(string="Connectors Displayed", default=False)

    _check_manual_confirmation_pct = models.Constraint(
        "CHECK(manual_confirmation_percentage >= 0 AND manual_confirmation_percentage <= 1)",
        "Auto-confirmation capacity percentage must be between 0% and 100%.",
    )
    _check_capacities_positive = models.Constraint(
        "CHECK(user_capacity >= 1 AND max_bookings >= 1)",
        "User capacity and simultaneous bookings must be at least 1.",
    )

    @api.depends("appointment_duration")
    def _compute_duration_label(self):
        for app_type in self:
            total_minutes = int(round((app_type.appointment_duration or 0.0) * 60))
            hours, minutes = divmod(total_minutes, 60)
            if hours and not minutes and hours < 24:
                app_type.appointment_duration_formatted = (
                    _("1 hour") if hours == 1 else _("%(h)d hours", h=hours)
                )
            elif hours and minutes:
                app_type.appointment_duration_formatted = _("%(h)dh %(m)02dm", h=hours, m=minutes)
            elif hours >= 24:
                days, rem_h = divmod(hours, 24)
                app_type.appointment_duration_formatted = (
                    _("%(d)dd %(h)dh", d=days, h=rem_h) if rem_h else _("%(d)d days", d=days)
                )
            else:
                app_type.appointment_duration_formatted = _("%(m)d min", m=minutes)

    @api.depends("auto_confirm", "manual_confirmation_percentage")
    def _compute_always_confirmed(self):
        for app_type in self:
            app_type.is_always_confirm = bool(
                app_type.auto_confirm and app_type.manual_confirmation_percentage >= 1.0 - 1e-6
            )

    @api.depends("manage_capacity")
    def _compute_simultaneous_limit(self):
        for app_type in self:
            if app_type.manage_capacity:
                app_type.max_bookings = 1
            elif not app_type.max_bookings:
                app_type.max_bookings = 1

    @api.depends("is_auto_assign")
    def _compute_assignment_mode(self):
        for app_type in self:
            app_type.assignment_method = "auto" if app_type.is_auto_assign else "manual"

    def _inverse_assignment_mode(self):
        for app_type in self:
            app_type.is_auto_assign = app_type.assignment_method == "auto"

    @api.depends("is_date_first")
    def _compute_first_step_mode(self):
        for app_type in self:
            app_type.select_first = "date" if app_type.is_date_first else "user_resource"

    def _inverse_first_step_mode(self):
        for app_type in self:
            app_type.is_date_first = app_type.select_first == "date"

    @api.depends("category")
    def _compute_schedule_ui_modes(self):
        for app_type in self:
            app_type.category_slot_scheduling = (
                "flexible" if app_type.category == "custom" else "weekly"
            )
            app_type.category_time_display = (
                "punctual_fields" if app_type.category == "punctual" else "recurring_fields"
            )

    def _inverse_schedule_slot_mode(self):
        for app_type in self:
            if app_type.category_slot_scheduling == "flexible":
                app_type.category = "custom"
                app_type.start_datetime = False
                app_type.end_datetime = False
            elif app_type.category == "custom":
                app_type.category = "recurring"

    def _inverse_schedule_window_mode(self):
        for app_type in self:
            if app_type.category == "custom":
                continue
            if app_type.category_time_display == "punctual_fields":
                app_type.category = "punctual"
            elif app_type.category == "punctual":
                app_type.category = "recurring"
                app_type.start_datetime = False
                app_type.end_datetime = False

    @api.depends("category")
    def _compute_default_show_avatars(self):
        for app_type in self:
            if app_type.category in ("custom", "anytime"):
                app_type.show_avatars = True

    @api.depends("schedule_based_on", "manage_capacity", "category")
    def _compute_congestion_cap(self):
        for app_type in self:
            if not (
                app_type.schedule_based_on == "resources"
                and app_type.manage_capacity
                and app_type.category != "custom"
            ):
                app_type.slot_interval_capacity = 0

    @api.depends("slot_ids")
    def _compute_slot_total(self):
        for app_type in self:
            app_type.slot_count = len(app_type.slot_ids)

    @api.depends("responsible_id", "create_uid")
    def _compute_slot_manage_right(self):
        is_mgr = self.env.user.has_group("appointment.group_appointment_manager")
        uid = self.env.uid
        for app_type in self:
            app_type.user_can_manage_slots = bool(
                is_mgr or app_type.responsible_id.id == uid or app_type.create_uid.id == uid
            )

    @api.depends("staff_user_ids")
    def _compute_assigned_staff_count(self):
        for app_type in self:
            app_type.staff_user_count = len(app_type.staff_user_ids)

    @api.depends("resource_ids")
    def _compute_assigned_resource_count(self):
        for app_type in self:
            app_type.resource_count = len(app_type.resource_ids)

    @api.depends("resource_ids.capacity")
    def _compute_total_resource_seats(self):
        for app_type in self:
            app_type.resource_total_capacity = sum(app_type.resource_ids.mapped("capacity"))

    @api.depends(
        "resource_ids", "resource_ids.name", "resource_ids.capacity", "resource_ids.sequence"
    )
    def _compute_first_resource_preview(self):
        for app_type in self:
            ordered = app_type.resource_ids.sorted(key=lambda r: (r.sequence, r.id))
            if ordered:
                first = ordered[0]
                app_type.first_resource_label = first.display_name
                app_type.first_resource_initial = (first.name or "?")[:1].upper()
                app_type.first_resource_color = (first.id % 10) + 1
                app_type.extra_resource_count = max(len(ordered) - 1, 0)
            else:
                app_type.first_resource_label = ""
                app_type.first_resource_initial = ""
                app_type.first_resource_color = 0
                app_type.extra_resource_count = 0

    @api.depends(
        "meeting_ids", "meeting_ids.active", "meeting_ids.appointment_status", "meeting_ids.stop"
    )
    def _compute_booking_stats(self):
        now = fields.Datetime.now()
        Event = self.env["calendar.event"].sudo()
        for app_type in self:
            if not app_type.id:
                app_type.appointment_count = 0
                app_type.appointment_count_request = 0
                app_type.appointment_count_upcoming = 0
                continue
            app_type.appointment_count = Event.search_count(
                [
                    ("appointment_type_id", "=", app_type.id),
                    ("active", "=", True),
                ]
            )
            app_type.appointment_count_request = Event.search_count(
                [
                    ("appointment_type_id", "=", app_type.id),
                    ("active", "=", True),
                    ("appointment_status", "=", "request"),
                ]
            )
            app_type.appointment_count_upcoming = Event.search_count(
                [
                    ("appointment_type_id", "=", app_type.id),
                    ("active", "=", True),
                    ("stop", ">=", now),
                    ("appointment_status", "in", ("request", "booked", "attended")),
                ]
            )

    @api.depends("appointment_invite_ids")
    def _compute_invite_total(self):
        for app_type in self:
            app_type.appointment_invite_count = len(app_type.appointment_invite_ids)

    def _compute_closing_day_links(self):
        Leave = self.env["appointment.leave"].sudo()
        for app_type in self:
            if not app_type.id:
                app_type.appointment_leave_ids = False
                app_type.appointment_leave_count = 0
                continue
            leaves = Leave.search(
                [
                    "|",
                    ("appointment_type_ids", "in", [app_type.id]),
                    "&",
                    ("appointment_type_ids", "=", False),
                    "|",
                    ("leave_type", "=", "appointments"),
                    "|",
                    "&",
                    ("leave_type", "=", "resources"),
                    ("resource_ids", "in", app_type.resource_ids.ids),
                    "&",
                    ("leave_type", "=", "users"),
                    ("user_ids", "in", app_type.staff_user_ids.ids),
                ]
            )
            app_type.appointment_leave_ids = leaves
            app_type.appointment_leave_count = len(leaves)

    @api.onchange("schedule_based_on")
    def _onchange_schedule_based_on(self):
        if self.schedule_based_on == "resources":
            self.staff_user_ids = False
        else:
            self.resource_ids = False
            self.slot_interval_capacity = 0

    @api.onchange("category_time_display")
    def _onchange_booking_window_mode(self):
        if self.category_time_display == "punctual_fields":
            now = fields.Datetime.now()
            if not self.start_datetime:
                self.start_datetime = now
            if not self.end_datetime:
                self.end_datetime = now + timedelta(days=7)

    @api.constrains("appointment_duration", "slot_ids")
    def _check_duration_and_slots(self):
        for app_type in self:
            if app_type.appointment_duration <= 0:
                raise ValidationError(_("Appointment duration must be strictly positive."))
            for slot in app_type.slot_ids.filtered(lambda s: s.slot_type == "recurring"):
                end_24 = slot._convert_end_hour_24_format(slot.end_hour)
                if (end_24 - slot.start_hour) + 1e-6 < app_type.appointment_duration:
                    raise ValidationError(
                        _(
                            "Recurring slot on weekday %(day)s is shorter "
                            "than the appointment duration.",
                            day=slot.weekday,
                        )
                    )

    @api.constrains("category", "start_datetime", "end_datetime")
    def _check_punctual_bounds(self):
        for app_type in self:
            if app_type.category == "punctual":
                if not app_type.start_datetime or not app_type.end_datetime:
                    raise ValidationError(
                        _("Date-limited appointment types require both start and end datetimes.")
                    )
                if app_type.start_datetime > app_type.end_datetime:
                    raise ValidationError(
                        _("Date-limited end datetime must be after start datetime.")
                    )
            else:
                if app_type.start_datetime or app_type.end_datetime:
                    raise ValidationError(
                        _(
                            "Start and end date limits are only allowed "
                            "on date-limited appointment types."
                        )
                    )

    @api.constrains("category", "staff_user_ids")
    def _check_unique_anytime_per_user(self):
        for app_type in self:
            if app_type.category != "anytime":
                continue
            for staff in app_type.staff_user_ids:
                dup = self.sudo().search_count(
                    [
                        ("id", "!=", app_type.id),
                        ("category", "=", "anytime"),
                        ("staff_user_ids", "in", [staff.id]),
                        ("active", "=", True),
                    ]
                )
                if dup:
                    raise ValidationError(
                        _(
                            'User "%(user)s" already has an active personal '
                            "Calendar Link appointment type.",
                            user=staff.name,
                        )
                    )

    @api.model
    def _get_default_slots(self, category="recurring"):
        if category == "custom":
            return []
        if category == "anytime":
            return [
                (0, 0, {"weekday": str(day), "start_hour": 7.0, "end_hour": 19.0})
                for day in range(1, 8)
            ]
        slots = []
        for day in range(1, 6):
            slots.append((0, 0, {"weekday": str(day), "start_hour": 9.0, "end_hour": 12.0}))
            slots.append((0, 0, {"weekday": str(day), "start_hour": 14.0, "end_hour": 17.0}))
        return slots

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            category = vals.get("category", "recurring")
            if category == "custom" and not vals.get("name"):
                vals["name"] = _("%(user)s - Let's meet", user=self.env.user.name)
            if "slot_ids" not in vals and category in ("recurring", "punctual", "anytime"):
                vals["slot_ids"] = self._get_default_slots(category)
            if "event_videocall_source" not in vals:
                vals["event_videocall_source"] = False if vals.get("location_id") else "discuss"
            if vals.get("schedule_based_on") == "resources":
                vals["staff_user_ids"] = [(5, 0, 0)]
            elif vals.get("schedule_based_on", "users") == "users":
                vals["resource_ids"] = [(5, 0, 0)]
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("schedule_based_on") == "resources":
            vals["staff_user_ids"] = [(5, 0, 0)]
        elif vals.get("schedule_based_on") == "users":
            vals["resource_ids"] = [(5, 0, 0)]
        res = super().write(vals)
        if "staff_user_ids" in vals or "resource_ids" in vals:
            for app_type in self:
                if "staff_user_ids" in vals:
                    allowed_u = app_type.staff_user_ids
                    for slot in app_type.slot_ids.filtered("restrict_to_user_ids"):
                        slot.restrict_to_user_ids &= allowed_u
                if "resource_ids" in vals:
                    allowed_r = app_type.resource_ids
                    for slot in app_type.slot_ids.filtered("restrict_to_resource_ids"):
                        slot.restrict_to_resource_ids &= allowed_r
        return res

    def unlink(self):
        leaves = (
            self.env["appointment.leave"]
            .sudo()
            .search(
                [
                    ("appointment_type_ids", "in", self.ids),
                ]
            )
        )
        deleting = set(self.ids)
        leaves_to_remove = leaves.filtered(
            lambda lv: (
                lv.appointment_type_ids
                and set(lv.appointment_type_ids.ids).issubset(deleting)
                and lv.leave_type == "appointments"
            )
        )
        res = super().unlink()
        if leaves_to_remove:
            leaves_to_remove.unlink()
        return res

    def _can_return_content(self, field_name=None, access_token=None):
        if field_name and field_name.startswith("image_"):
            if self.is_published:
                return True
            if access_token:
                invite = (
                    self.env["appointment.invite"]
                    .sudo()
                    .search(
                        [
                            ("access_token", "=", access_token),
                            ("appointment_type_ids", "in", [self.id]),
                        ],
                        limit=1,
                    )
                )
                if invite:
                    return True
        return super()._can_return_content(field_name=field_name, access_token=access_token)

    def action_add_video_call(self):
        self.ensure_one()
        self.event_videocall_source = "discuss"

    # ------------------------------------------------------------------
    # Availability & Slot Generation Engine (R1-R5)
    # ------------------------------------------------------------------

    def _get_appointment_slots(
        self,
        timezone_name,
        filter_users=None,
        filter_resources=None,
        asked_capacity=1,
        reference_date=None,
    ):
        """Return monthly availability grid for public booking & Calendar overlays."""
        self.ensure_one()
        if not self.active:
            return []
        asked_capacity = max(int(asked_capacity or 1), 1)
        visitor_tz = self._safe_zoneinfo(timezone_name or self.appointment_tz or "UTC")
        ref_utc = reference_date or fields.Datetime.now()
        if ref_utc.tzinfo is not None:
            ref_utc = ref_utc.astimezone(UTC).replace(tzinfo=None)

        raw_slots = self._slots_generate(ref_utc)
        if not raw_slots:
            return []

        filled_slots = self._slots_fill_availability(
            raw_slots,
            filter_users=filter_users,
            filter_resources=filter_resources,
            asked_capacity=asked_capacity,
        )
        if not filled_slots:
            return []

        if (
            self.schedule_based_on == "resources"
            and self.manage_capacity
            and self.category != "custom"
            and self.slot_interval_capacity > 0
        ):
            filled_slots = self._filter_slots_interval_available(filled_slots, asked_capacity)

        if not filled_slots:
            return []

        return self._format_slots_into_months(filled_slots, visitor_tz, ref_utc)

    @staticmethod
    def _safe_zoneinfo(tz_name):
        try:
            return ZoneInfo(tz_name or "UTC")
        except Exception:
            return ZoneInfo("UTC")

    def _slots_generate(self, reference_utc):
        """Generate candidate raw slots ``{'start_utc', 'end_utc', 'slot', 'allday'}``."""
        self.ensure_one()
        app_tz = self._safe_zoneinfo(self.appointment_tz)
        min_start_utc = reference_utc + timedelta(hours=self.min_schedule_hours or 0.0)
        duration_td = timedelta(hours=self.appointment_duration or 1.0)
        interval_hours = self.slot_creation_interval or self.appointment_duration or 1.0
        interval_td = timedelta(hours=max(interval_hours, 1.0 / 60.0))

        candidates = []
        if self.category == "custom":
            for slot in self.slot_ids.filtered(lambda s: s.slot_type == "unique"):
                if not slot.start_datetime or not slot.end_datetime:
                    continue
                if slot.start_datetime < min_start_utc:
                    continue
                end_dt = slot.end_datetime
                if slot.allday and end_dt <= slot.start_datetime:
                    end_dt = slot.start_datetime + timedelta(days=1)
                candidates.append(
                    {
                        "start_utc": slot.start_datetime,
                        "end_utc": end_dt,
                        "slot": slot,
                        "allday": bool(slot.allday),
                    }
                )
            candidates.sort(key=lambda c: c["start_utc"])
            return candidates

        if self.category == "punctual":
            if not self.start_datetime or not self.end_datetime:
                return []
            window_start_utc = max(min_start_utc, self.start_datetime)
            window_end_utc = self.end_datetime
        else:
            window_start_utc = min_start_utc
            window_end_utc = reference_utc + timedelta(days=max(self.max_schedule_days, 0))

        if window_start_utc > window_end_utc:
            return []

        local_start = window_start_utc.replace(tzinfo=UTC).astimezone(app_tz)
        local_end = window_end_utc.replace(tzinfo=UTC).astimezone(app_tz)
        end_date = local_end.date()
        # For non-punctual schedules, allow slots through the end of max_schedule_days local day
        hard_stop_utc = (
            window_end_utc
            if self.category == "punctual"
            else datetime.combine(end_date + timedelta(days=1), time(0, 0), tzinfo=app_tz)
            .astimezone(UTC)
            .replace(tzinfo=None)
        )

        slots_by_weekday = {}
        for slot in self.slot_ids.filtered(lambda s: s.slot_type == "recurring"):
            slots_by_weekday.setdefault(int(slot.weekday), []).append(slot)

        cur_day = local_start.date()
        seen_keys = set()
        while cur_day <= end_date:
            iso_wd = cur_day.isoweekday()
            for slot in slots_by_weekday.get(iso_wd, ()):
                start_h = int(slot.start_hour)
                start_m = int(round((slot.start_hour - start_h) * 60))
                if start_m == 60:
                    start_h += 1
                    start_m = 0
                end_24 = slot._convert_end_hour_24_format(slot.end_hour)
                end_h = int(end_24)
                end_m = int(round((end_24 - end_h) * 60))
                if end_m == 60:
                    end_h += 1
                    end_m = 0

                win_s_local = datetime.combine(cur_day, time(start_h, start_m), tzinfo=app_tz)
                if end_h >= 24:
                    win_e_local = datetime.combine(
                        cur_day + timedelta(days=1), time(0, 0), tzinfo=app_tz
                    )
                else:
                    win_e_local = datetime.combine(cur_day, time(end_h, end_m), tzinfo=app_tz)

                win_s_utc = win_s_local.astimezone(UTC).replace(tzinfo=None)
                win_e_utc = win_e_local.astimezone(UTC).replace(tzinfo=None)

                cursor = win_s_utc
                while cursor + duration_td <= win_e_utc:
                    slot_end = cursor + duration_td
                    if cursor >= window_start_utc and slot_end <= hard_stop_utc:
                        dedup_key = (cursor, slot_end, slot.id)
                        if dedup_key not in seen_keys:
                            seen_keys.add(dedup_key)
                            candidates.append(
                                {
                                    "start_utc": cursor,
                                    "end_utc": slot_end,
                                    "slot": slot,
                                    "allday": False,
                                }
                            )
                    cursor += interval_td
            cur_day += timedelta(days=1)

        candidates.sort(key=lambda c: (c["start_utc"], c["end_utc"]))
        return candidates

    def _slots_fill_availability(
        self,
        raw_slots,
        filter_users=None,
        filter_resources=None,
        asked_capacity=1,
    ):
        self.ensure_one()
        if self.schedule_based_on == "users":
            return self._slots_fill_users_availability(
                raw_slots, filter_users=filter_users, asked_capacity=asked_capacity
            )
        return self._slots_fill_resources_availability(
            raw_slots, filter_resources=filter_resources, asked_capacity=asked_capacity
        )

    def _slots_fill_users_availability(self, raw_slots, filter_users=None, asked_capacity=1):
        self.ensure_one()
        users = self.staff_user_ids
        if filter_users is not None:
            users = users & filter_users
        if not users:
            return []

        min_start = min(s["start_utc"] for s in raw_slots)
        max_end = max(s["end_utc"] for s in raw_slots)
        leave_map = self.env["appointment.leave"]._get_appointment_leave_intervals(
            min_start, max_end, appointment_type=self, users=users
        )

        # Fetch potentially overlapping non-declined busy events for all candidate staff partners
        partner_ids = users.mapped("partner_id").ids
        Event = self.env["calendar.event"].sudo()
        # Expand search by 1 day on each side to safely capture all-day events across timezones
        busy_events = Event.search(
            [
                ("active", "=", True),
                ("show_as", "=", "busy"),
                ("partner_ids", "in", partner_ids),
                ("start", "<", max_end + timedelta(days=1)),
                ("stop", ">", min_start - timedelta(days=1)),
            ]
        )
        attendees = (
            self.env["calendar.attendee"]
            .sudo()
            .search(
                [
                    ("event_id", "in", busy_events.ids),
                    ("partner_id", "in", partner_ids),
                ]
            )
        )
        declined_pairs = {
            (att.event_id.id, att.partner_id.id) for att in attendees if att.state == "declined"
        }
        events_by_partner = {pid: [] for pid in partner_ids}
        for ev in busy_events:
            for pid in ev.partner_ids.ids:
                if pid in events_by_partner and (ev.id, pid) not in declined_pairs:
                    events_by_partner[pid].append(ev)

        # Prefetch booking lines for same appointment type to track capacity/max_bookings
        lines = (
            self.env["appointment.booking.line"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("appointment_type_id", "=", self.id),
                    ("event_start", "<", max_end),
                    ("event_stop", ">", min_start),
                ]
            )
        )
        lines_by_event = {}
        for ln in lines:
            lines_by_event.setdefault(ln.calendar_event_id.id, []).append(ln)

        merged_by_interval = {}
        for item in raw_slots:
            slot_rec = item["slot"]
            start_utc = item["start_utc"]
            end_utc = item["end_utc"]
            allowed_users = (
                (users & slot_rec.restrict_to_user_ids) if slot_rec.restrict_to_user_ids else users
            )
            avail_users = []
            for usr in allowed_users:
                if self._slot_availability_is_user_available(
                    usr,
                    start_utc,
                    end_utc,
                    asked_capacity=asked_capacity,
                    leave_intervals=leave_map.get(usr.id),
                    partner_events=events_by_partner.get(usr.partner_id.id, ()),
                    lines_by_event=lines_by_event,
                ):
                    avail_users.append(usr)
            if not avail_users:
                continue

            key = (start_utc, end_utc, item["allday"])
            entry = merged_by_interval.get(key)
            if entry is None:
                merged_by_interval[key] = {
                    "start_utc": start_utc,
                    "end_utc": end_utc,
                    "allday": item["allday"],
                    "available_staff_users": list(avail_users),
                    "available_resources": [],
                }
            else:
                existing_ids = {u.id for u in entry["available_staff_users"]}
                for u in avail_users:
                    if u.id not in existing_ids:
                        entry["available_staff_users"].append(u)
                        existing_ids.add(u.id)

        result = list(merged_by_interval.values())
        for entry in result:
            # Shuffle candidate staff for balanced load distribution when auto-assigned (R3)
            if self.is_auto_assign and len(entry["available_staff_users"]) > 1:
                random.shuffle(entry["available_staff_users"])
        result.sort(key=lambda s: (s["start_utc"], s["end_utc"]))
        return result

    def _slot_availability_is_user_available(
        self,
        staff_user,
        start_utc,
        end_utc,
        asked_capacity=1,
        leave_intervals=None,
        partner_events=None,
        lines_by_event=None,
    ):
        """Return True iff ``staff_user`` can accept ``asked_capacity`` on the slot."""
        self.ensure_one()
        start_aware = start_utc.replace(tzinfo=UTC)
        end_aware = end_utc.replace(tzinfo=UTC)

        if leave_intervals:
            for lv_s, lv_e, _ in leave_intervals:
                if lv_s < end_aware and lv_e > start_aware:
                    return False

        user_tz = self._safe_zoneinfo(staff_user.tz or self.appointment_tz or "UTC")
        slot_local_start = start_aware.astimezone(user_tz)
        slot_local_end = end_aware.astimezone(user_tz)

        if partner_events is None:
            partner_events = (
                self.env["calendar.event"]
                .sudo()
                .search(
                    [
                        ("active", "=", True),
                        ("show_as", "=", "busy"),
                        ("partner_ids", "in", [staff_user.partner_id.id]),
                        ("start", "<", end_utc + timedelta(days=1)),
                        ("stop", ">", start_utc - timedelta(days=1)),
                    ]
                )
            )
            declined = set(
                self.env["calendar.attendee"]
                .sudo()
                .search(
                    [
                        ("event_id", "in", partner_events.ids),
                        ("partner_id", "=", staff_user.partner_id.id),
                        ("state", "=", "declined"),
                    ]
                )
                .mapped("event_id")
                .ids
            )
            partner_events = [e for e in partner_events if e.id not in declined]

        if lines_by_event is None:
            lines_by_event = {}
            ev_ids = [e.id for e in partner_events if e.appointment_type_id.id == self.id]
            if ev_ids:
                for ln in (
                    self.env["appointment.booking.line"]
                    .sudo()
                    .search(
                        [
                            ("calendar_event_id", "in", ev_ids),
                            ("active", "=", True),
                        ]
                    )
                ):
                    lines_by_event.setdefault(ln.calendar_event_id.id, []).append(ln)

        same_type_used = 0
        for ev in partner_events:
            if ev.allday:
                ev_start_date = ev.start_date or (ev.start.date() if ev.start else None)
                ev_stop_date = ev.stop_date or (ev.stop.date() if ev.stop else None)
                if not ev_start_date or not ev_stop_date:
                    continue
                allday_s = datetime.combine(ev_start_date, time(0, 0), tzinfo=user_tz)
                allday_e = datetime.combine(
                    ev_stop_date + timedelta(days=1), time(0, 0), tzinfo=user_tz
                )
                if allday_s < slot_local_end and allday_e > slot_local_start:
                    return False
                continue

            if not (ev.start < end_utc and ev.stop > start_utc):
                continue

            if ev.appointment_type_id.id != self.id:
                return False

            ev_lines = lines_by_event.get(ev.id, ())
            if ev_lines:
                same_type_used += sum(ln.capacity_used for ln in ev_lines)
            else:
                same_type_used += 1

        max_cap = self.user_capacity if self.manage_capacity else self.max_bookings
        remaining = max_cap - same_type_used
        return remaining >= asked_capacity

    def _get_users_remaining_capacity(self, users, start_utc, end_utc):
        """Return ``{user_id: remaining_capacity}`` for ``users`` over ``[start_utc, end_utc)``."""
        self.ensure_one()
        max_cap = self.user_capacity if self.manage_capacity else self.max_bookings
        result = {}
        leave_map = self.env["appointment.leave"]._get_appointment_leave_intervals(
            start_utc, end_utc, appointment_type=self, users=users
        )
        for usr in users:
            if not self._slot_availability_is_user_available(
                usr, start_utc, end_utc, asked_capacity=1, leave_intervals=leave_map.get(usr.id)
            ):
                result[usr.id] = 0
                continue
            events = (
                self.env["calendar.event"]
                .sudo()
                .search(
                    [
                        ("active", "=", True),
                        ("show_as", "=", "busy"),
                        ("appointment_type_id", "=", self.id),
                        ("partner_ids", "in", [usr.partner_id.id]),
                        ("start", "<", end_utc),
                        ("stop", ">", start_utc),
                    ]
                )
            )
            used = 0
            for ev in events:
                used += sum(ev.booking_line_ids.mapped("capacity_used")) or 1
            result[usr.id] = max(max_cap - used, 0)
        return result

    def _slots_fill_resources_availability(
        self, raw_slots, filter_resources=None, asked_capacity=1
    ):
        self.ensure_one()
        resources = self.resource_ids.sorted(key=lambda r: (r.sequence, r.id))
        if filter_resources is not None:
            resources = resources & filter_resources
        if not resources:
            return []

        min_start = min(s["start_utc"] for s in raw_slots)
        max_end = max(s["end_utc"] for s in raw_slots)
        leave_map = self.env["appointment.leave"]._get_appointment_leave_intervals(
            min_start, max_end, appointment_type=self, resources=resources
        )
        all_lines = (
            self.env["appointment.booking.line"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("appointment_resource_id", "in", resources.ids),
                    ("event_start", "<", max_end),
                    ("event_stop", ">", min_start),
                ]
            )
        )
        lines_by_res = {r.id: [] for r in resources}
        for ln in all_lines:
            lines_by_res.setdefault(ln.appointment_resource_id.id, []).append(ln)

        merged_by_interval = {}
        for item in raw_slots:
            slot_rec = item["slot"]
            start_utc = item["start_utc"]
            end_utc = item["end_utc"]
            candidate_res = (
                (resources & slot_rec.restrict_to_resource_ids)
                if slot_rec.restrict_to_resource_ids
                else resources
            )
            if not candidate_res:
                continue

            rem_cap = self._get_resources_remaining_capacity(
                candidate_res,
                start_utc,
                end_utc,
                leave_map=leave_map,
                lines_by_res=lines_by_res,
            )
            selected = self._slot_availability_select_best_resources(
                candidate_res, rem_cap, asked_capacity
            )
            if not selected:
                continue

            # Also compute individually bookable resources (for manual resource picker)
            avail_single = [r for r in candidate_res if rem_cap.get(r.id, 0) >= asked_capacity]
            if not avail_single:
                avail_single = list(selected)

            key = (start_utc, end_utc, item["allday"])
            if key not in merged_by_interval:
                merged_by_interval[key] = {
                    "start_utc": start_utc,
                    "end_utc": end_utc,
                    "allday": item["allday"],
                    "available_staff_users": [],
                    "available_resources": avail_single,
                    "best_resources": list(selected),
                    "remaining_capacity_map": rem_cap,
                }
            else:
                existing_ids = {r.id for r in merged_by_interval[key]["available_resources"]}
                for r in avail_single:
                    if r.id not in existing_ids:
                        merged_by_interval[key]["available_resources"].append(r)
                        existing_ids.add(r.id)

        result = list(merged_by_interval.values())
        result.sort(key=lambda s: (s["start_utc"], s["end_utc"]))
        return result

    def _get_resources_remaining_capacity(
        self, resources, start_utc, end_utc, leave_map=None, lines_by_res=None
    ):
        """Return ``{resource_id: remaining_capacity}`` over ``[start_utc, end_utc)``."""
        self.ensure_one()
        start_aware = start_utc.replace(tzinfo=UTC)
        end_aware = end_utc.replace(tzinfo=UTC)
        if leave_map is None:
            leave_map = self.env["appointment.leave"]._get_appointment_leave_intervals(
                start_utc, end_utc, appointment_type=self, resources=resources
            )
        if lines_by_res is None:
            lines = (
                self.env["appointment.booking.line"]
                .sudo()
                .search(
                    [
                        ("active", "=", True),
                        ("appointment_resource_id", "in", resources.ids),
                        ("event_start", "<", end_utc),
                        ("event_stop", ">", start_utc),
                    ]
                )
            )
            lines_by_res = {r.id: [] for r in resources}
            for ln in lines:
                lines_by_res.setdefault(ln.appointment_resource_id.id, []).append(ln)

        result = {}
        for res in resources:
            # Check closing days
            closed = False
            for lv_s, lv_e, _lv in leave_map.get(res.id, ()):
                if lv_s < end_aware and lv_e > start_aware:
                    closed = True
                    break
            if closed:
                result[res.id] = 0
                continue

            overlapping = [
                ln
                for ln in lines_by_res.get(res.id, ())
                if ln.event_start
                and ln.event_stop
                and ln.event_start < end_utc
                and ln.event_stop > start_utc
            ]

            if not self.manage_capacity:
                # Non-capacity mode: allow up to max_bookings for same appointment type,
                # block if any overlapping booking belongs to another appointment type
                if any(ln.appointment_type_id.id != self.id for ln in overlapping):
                    result[res.id] = 0
                else:
                    used = len(overlapping)
                    result[res.id] = max(self.max_bookings - used, 0)
            else:
                if not res.shareable:
                    result[res.id] = 0 if overlapping else res.capacity
                else:
                    # Shareable resource can host concurrent bookings up to its capacity
                    if any(ln.appointment_type_id.id != self.id for ln in overlapping):
                        used_other = sum(ln.capacity_used for ln in overlapping)
                        result[res.id] = max(res.capacity - used_other, 0)
                    else:
                        used = sum(ln.capacity_used for ln in overlapping)
                        result[res.id] = max(res.capacity - used, 0)
        return result

    def _get_resources_remaining_capacity_combined(self, resources, start_utc, end_utc):
        """Return ``(remaining_map, best_combination_map)`` including linked combinations."""
        self.ensure_one()
        rem_map = self._get_resources_remaining_capacity(resources, start_utc, end_utc)
        free_full = resources.filtered(lambda r: rem_map.get(r.id, 0) == r.capacity)
        combos = free_full._get_best_combination_per_capacity(
            sum(free_full.mapped("capacity")) or 1
        )
        return rem_map, combos

    def _slot_availability_select_best_resources(self, resources, rem_cap, asked_capacity):
        """Pick the optimal single resource or linked combination for ``asked_capacity`` (R4)."""
        self.ensure_one()
        ordered = resources.sorted(key=lambda r: (r.sequence, r.id))
        if not self.manage_capacity:
            for res in ordered:
                if rem_cap.get(res.id, 0) >= asked_capacity:
                    return res
            return self.env["appointment.resource"]

        # 1. Check single resources that can satisfy asked_capacity directly
        single_candidates = [r for r in ordered if rem_cap.get(r.id, 0) >= asked_capacity]
        # Prefer exact match first, otherwise smallest remaining capacity >= asked_capacity
        best_single = None
        if single_candidates:
            best_single = min(
                single_candidates,
                key=lambda r: (rem_cap[r.id], r.capacity, r.sequence, r.id),
            )
            if rem_cap[best_single.id] == asked_capacity:
                return best_single

        # 2. Check linked combinations among completely free resources
        # Only untouched (full remaining capacity) resources can be combined via linked_resource_ids
        combinable = ordered.filtered(
            lambda r: rem_cap.get(r.id, 0) == r.capacity and r.capacity > 0
        )
        combos = combinable._get_best_combination_per_capacity(asked_capacity)
        valid_combos = [(cap, res_set) for cap, res_set in combos.items() if cap >= asked_capacity]
        if best_single:
            valid_combos.append((rem_cap[best_single.id], best_single))

        if not valid_combos:
            return self.env["appointment.resource"]

        # Smallest total capacity >= asked_capacity, then fewest resources, then lowest sequence
        _best_cap, best_set = min(
            valid_combos,
            key=lambda pair: (
                pair[0],
                len(pair[1]),
                tuple((r.sequence, r.id) for r in pair[1]),
            ),
        )
        return best_set

    def _get_resources_for_capacity(self, resources, start_utc, end_utc, asked_capacity):
        """Return list of ``(resource, capacity_reserved)`` pairs allocating ``asked_capacity``."""
        self.ensure_one()
        rem_cap = self._get_resources_remaining_capacity(resources, start_utc, end_utc)
        selected = self._slot_availability_select_best_resources(resources, rem_cap, asked_capacity)
        if not selected:
            return []
        allocations = []
        remaining = asked_capacity
        for res in selected.sorted(key=lambda r: (r.sequence, r.id)):
            avail = rem_cap.get(res.id, 0)
            take = min(remaining, avail) if self.manage_capacity else 1
            if take > 0:
                allocations.append((res, take))
                remaining -= take
            if remaining <= 0:
                break
        return allocations if remaining <= 0 else []

    def _filter_slots_interval_available(self, filled_slots, asked_capacity):
        """Enforce ``slot_interval_capacity`` cap on [slot_start, slot_start + interval)."""
        self.ensure_one()
        cap_limit = self.slot_interval_capacity
        if cap_limit <= 0 or not filled_slots:
            return filled_slots
        interval_td = timedelta(
            hours=max(self.slot_creation_interval or self.appointment_duration or 1.0, 1.0 / 60.0)
        )
        min_start = min(s["start_utc"] for s in filled_slots)
        max_end = max(s["start_utc"] for s in filled_slots) + interval_td
        lines = (
            self.env["appointment.booking.line"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("appointment_type_id", "=", self.id),
                    ("event_start", ">=", min_start),
                    ("event_start", "<", max_end),
                ]
            )
        )
        kept = []
        for slot in filled_slots:
            w_start = slot["start_utc"]
            w_end = w_start + interval_td
            reserved = sum(
                ln.capacity_reserved
                for ln in lines
                if ln.event_start and w_start <= ln.event_start < w_end
            )
            if reserved + asked_capacity <= cap_limit:
                kept.append(slot)
        return kept

    def _format_slots_into_months(self, filled_slots, visitor_tz, ref_utc):
        today_local = ref_utc.replace(tzinfo=UTC).astimezone(visitor_tz).date()
        slots_by_date = {}
        for s in filled_slots:
            s_local = s["start_utc"].replace(tzinfo=UTC).astimezone(visitor_tz)
            e_local = s["end_utc"].replace(tzinfo=UTC).astimezone(visitor_tz)
            day_key = s_local.date()
            duration_h = (s["end_utc"] - s["start_utc"]).total_seconds() / 3600.0
            hour_label = s_local.strftime("%I:%M %p").lstrip("0")
            if s["allday"]:
                hour_label = _("All day")
            elif duration_h >= 24.0:
                hour_label = f"{s_local.strftime('%b %d')} - {e_local.strftime('%b %d')}"
            slot_payload = {
                "datetime": s_local.strftime("%Y-%m-%d %H:%M:%S"),
                "utc_datetime": s["start_utc"].strftime("%Y-%m-%d %H:%M:%S"),
                "utc_stop": s["end_utc"].strftime("%Y-%m-%d %H:%M:%S"),
                "hours": hour_label,
                "duration": round(duration_h, 4),
                "allday": s["allday"],
                "available_staff_users": [
                    {"id": u.id, "name": u.name} for u in s.get("available_staff_users", ())
                ],
                "available_resources": [
                    {"id": r.id, "name": r.display_name, "capacity": r.capacity}
                    for r in s.get("available_resources", ())
                ],
                "available_resource_ids": [r.id for r in s.get("available_resources", ())],
                "staff_user_id": (
                    s["available_staff_users"][0].id if s.get("available_staff_users") else False
                ),
            }
            slots_by_date.setdefault(day_key, []).append(slot_payload)

        # Sort long/allday slots first within each day
        for day_slots in slots_by_date.values():
            day_slots.sort(
                key=lambda x: (0 if (x["allday"] or x["duration"] >= 24) else 1, x["utc_datetime"])
            )

        min_day = min(slots_by_date.keys())
        max_day = max(slots_by_date.keys())
        months = []
        cal = py_calendar.Calendar(firstweekday=6)  # Sunday first (matches screenshots 18/19/27)
        cur_y, cur_m = min_day.year, min_day.month
        while (cur_y, cur_m) <= (max_day.year, max_day.month):
            weeks = []
            for week_dates in cal.monthdatescalendar(cur_y, cur_m):
                week_cells = []
                for d in week_dates:
                    in_month = d.month == cur_m
                    day_slots = slots_by_date.get(d, []) if in_month else []
                    week_cells.append(
                        {
                            "day": d,
                            "day_str": d.isoformat(),
                            "day_num": d.day,
                            "in_month": in_month,
                            "is_weekend": d.weekday() in (5, 6),
                            "is_today": d == today_local,
                            "is_past": d < today_local,
                            "slots": day_slots,
                        }
                    )
                weeks.append(week_cells)
            months.append(
                {
                    "month": date(cur_y, cur_m, 1).strftime("%B %Y"),
                    "year": cur_y,
                    "month_num": cur_m,
                    "weeks": weeks,
                }
            )
            if cur_m == 12:
                cur_y += 1
                cur_m = 1
            else:
                cur_m += 1
        return months

    def _lock_for_booking(self, records):
        """Serialize concurrent bookings on the selected resources or staff users (R49).

        Writes each target row's write date through a FOR NO KEY UPDATE NOWAIT
        subselect so a concurrent transaction on the same record gets a
        concurrency error and retries. An empty record set does nothing.
        """
        self.ensure_one()
        if not records:
            return
        tables = {
            "appointment.resource": "appointment_resource",
            "res.users": "res_users",
        }
        table = tables.get(records._name)
        if not table:
            raise ValueError(f"Unsupported booking target model: {records._name}")
        self.env.cr.execute(
            SQL(
                "UPDATE %s SET write_date = write_date WHERE id IN "
                "(SELECT id FROM %s WHERE id IN %s FOR NO KEY UPDATE NOWAIT)",
                SQL.identifier(table),
                SQL.identifier(table),
                tuple(records.ids),
            )
        )
        records.invalidate_recordset(["write_date"])

    def _check_appointment_is_valid_slot(
        self,
        start_utc,
        duration,
        staff_user=None,
        resources=None,
        asked_capacity=1,
        reference_date=None,
    ):
        """Re-verify live slot validity before booking/rescheduling (race-condition guard)."""
        self.ensure_one()
        if not self.active:
            return False
        end_utc = start_utc + timedelta(hours=duration)
        ref_utc = reference_date or fields.Datetime.now()
        if start_utc < ref_utc + timedelta(hours=self.min_schedule_hours or 0.0) - timedelta(
            seconds=60
        ):
            return False
        if self.category == "punctual":
            if not self.start_datetime or not self.end_datetime:
                return False
            if start_utc < self.start_datetime or end_utc > self.end_datetime:
                return False

        if self.schedule_based_on == "users":
            candidates = staff_user if staff_user else self.staff_user_ids
            candidates = candidates & self.staff_user_ids
            return any(
                self._slot_availability_is_user_available(
                    u, start_utc, end_utc, asked_capacity=asked_capacity
                )
                for u in candidates
            )

        candidates = resources if resources else self.resource_ids
        candidates = candidates & self.resource_ids
        allocs = self._get_resources_for_capacity(candidates, start_utc, end_utc, asked_capacity)
        if not allocs:
            return False
        if self.manage_capacity and self.category != "custom" and self.slot_interval_capacity > 0:
            interval_td = timedelta(
                hours=max(
                    self.slot_creation_interval or self.appointment_duration or 1.0, 1.0 / 60.0
                )
            )
            lines = (
                self.env["appointment.booking.line"]
                .sudo()
                .search(
                    [
                        ("active", "=", True),
                        ("appointment_type_id", "=", self.id),
                        ("event_start", ">=", start_utc),
                        ("event_start", "<", start_utc + interval_td),
                    ]
                )
            )
            if (
                sum(lines.mapped("capacity_reserved")) + asked_capacity
                > self.slot_interval_capacity
            ):
                return False
        return True

    def _get_default_appointment_status(
        self, start_utc, stop_utc, asked_capacity=1, exclude_event_id=None
    ):
        """Compute initial status ('booked' or 'request') per R5 auto-confirm threshold."""
        self.ensure_one()
        if not self.auto_confirm:
            return "request"
        if self.manual_confirmation_percentage >= 1.0 - 1e-6:
            return "booked"
        if self.schedule_based_on == "resources":
            total_cap = (
                self.resource_total_capacity
                if self.manage_capacity
                else len(self.resource_ids) * max(self.max_bookings, 1)
            )
        else:
            total_cap = (
                len(self.staff_user_ids) * max(self.user_capacity, 1)
                if self.manage_capacity
                else len(self.staff_user_ids) * max(self.max_bookings, 1)
            )
        if total_cap <= 0:
            return "request"

        line_domain = [
            ("active", "=", True),
            ("appointment_type_id", "=", self.id),
            ("event_start", "<", stop_utc),
            ("event_stop", ">", start_utc),
        ]
        if exclude_event_id:
            line_domain.append(("calendar_event_id", "!=", exclude_event_id))
        overlapping_lines = self.env["appointment.booking.line"].sudo().search(line_domain)
        already_used = sum(overlapping_lines.mapped("capacity_used"))
        # Include any staff bookings without explicit booking lines
        if self.schedule_based_on == "users":
            ev_with_lines = set(overlapping_lines.mapped("calendar_event_id").ids)
            ev_domain = [
                ("active", "=", True),
                ("appointment_type_id", "=", self.id),
                ("start", "<", stop_utc),
                ("stop", ">", start_utc),
            ]
            if exclude_event_id:
                ev_domain.append(("id", "!=", exclude_event_id))
            if ev_with_lines:
                ev_domain.append(("id", "not in", list(ev_with_lines)))
            already_used += self.env["calendar.event"].sudo().search_count(ev_domain)

        ratio = (already_used + asked_capacity) / float(total_cap)
        return "booked" if ratio <= self.manual_confirmation_percentage + 1e-9 else "request"

    def _prepare_calendar_event_values(
        self,
        asked_capacity,
        booking_line_values,
        description,
        duration,
        appointment_invite,
        guests,
        name,
        customer,
        staff_user,
        start_utc,
        stop_utc,
        allday=False,
    ):
        self.ensure_one()
        partner_ids = {customer.id}
        organizer = staff_user or self.responsible_id or self.env.user
        if self.schedule_based_on == "users" and staff_user:
            partner_ids.add(staff_user.partner_id.id)
        if guests:
            partner_ids.update(guests.ids)
        status = self._get_default_appointment_status(
            start_utc, stop_utc, asked_capacity=asked_capacity
        )
        vals = {
            "name": name,
            "start": start_utc,
            "stop": stop_utc,
            "duration": duration,
            "allday": allday,
            "location": self.location or False,
            "description": description or False,
            "user_id": organizer.id if organizer else False,
            "partner_ids": [(6, 0, list(partner_ids))],
            "alarm_ids": [(6, 0, self.reminder_ids.ids)],
            "appointment_type_id": self.id,
            "appointment_booker_id": customer.id,
            "appointment_invite_id": appointment_invite.id if appointment_invite else False,
            "appointment_status": status,
            "booking_line_ids": [(0, 0, lv) for lv in booking_line_values],
            "is_draft": False,
        }
        return vals

    def calendar_get_available_slots(self, start_str, stop_str):
        """Return flat list of available slot dicts for Calendar view overlay."""
        self.ensure_one()
        start_dt = fields.Datetime.to_datetime(start_str) or fields.Datetime.now()
        tz_name = self.env.user.tz or self.appointment_tz or "UTC"
        months = self._get_appointment_slots(tz_name, reference_date=start_dt)
        stop_dt = fields.Datetime.to_datetime(stop_str)
        out = []
        for m in months:
            for wk in m["weeks"]:
                for day_cell in wk:
                    for sl in day_cell["slots"]:
                        s_utc = fields.Datetime.to_datetime(sl["utc_datetime"])
                        if stop_dt and s_utc >= stop_dt:
                            continue
                        if s_utc < start_dt - timedelta(days=1):
                            continue
                        out.append(
                            {
                                "start": sl["utc_datetime"],
                                "stop": sl["utc_stop"],
                                "allday": sl["allday"],
                            }
                        )
        return out

    # ------------------------------------------------------------------
    # Backend Actions & Template Picker
    # ------------------------------------------------------------------

    @api.model
    def get_appointment_type_templates_data(self):
        return [
            {
                "key": "meeting",
                "title": _("Meeting"),
                "subtitle": _("In-person consultation or office visit with a team member."),
                "icon": "groups",
                "duration": _("30 min"),
                "schedule_based_on": "users",
            },
            {
                "key": "video_call",
                "title": _("Video Call"),
                "subtitle": _("Online appointment with an instant Discuss video link."),
                "icon": "videocam",
                "duration": _("30 min"),
                "schedule_based_on": "users",
            },
            {
                "key": "table_booking",
                "title": _("Table Booking"),
                "subtitle": _(
                    "Reserve capacity-managed tables with group sizing and combinations."
                ),
                "icon": "restaurant",
                "duration": _("2 hours"),
                "schedule_based_on": "resources",
            },
            {
                "key": "book_resource",
                "title": _("Book a Resource"),
                "subtitle": _("Schedule rooms, courts, or equipment by dedicated time slot."),
                "icon": "meeting_room",
                "duration": _("1 hour"),
                "schedule_based_on": "resources",
            },
        ]

    @api.model
    def action_setup_appointment_type_template(self, template_key):
        user = self.env.user
        company_partner = self.env.company.partner_id
        vals = {
            "name": _("New Appointment"),
            "appointment_tz": user.tz or "UTC",
            "responsible_id": user.id,
            "is_published": True,
        }
        if template_key == "meeting":
            vals.update(
                {
                    "name": _("Meeting"),
                    "appointment_duration": 0.5,
                    "slot_creation_interval": 0.5,
                    "schedule_based_on": "users",
                    "staff_user_ids": [(6, 0, [user.id])],
                    "location_id": company_partner.id if company_partner else False,
                    "event_videocall_source": False,
                }
            )
        elif template_key == "video_call":
            vals.update(
                {
                    "name": _("Video Call"),
                    "appointment_duration": 0.5,
                    "slot_creation_interval": 0.5,
                    "schedule_based_on": "users",
                    "staff_user_ids": [(6, 0, [user.id])],
                    "location_id": False,
                    "event_videocall_source": "discuss",
                }
            )
        elif template_key == "table_booking":
            table_res = self.env["appointment.resource"].search([("capacity", ">", 1)], limit=4)
            if not table_res:
                table_res = self.env["appointment.resource"].create(
                    [
                        {"name": _("Table 1"), "capacity": 2, "sequence": 1},
                        {"name": _("Table 2"), "capacity": 4, "sequence": 2},
                    ]
                )
            vals.update(
                {
                    "name": _("Table Booking"),
                    "appointment_duration": 2.0,
                    "slot_creation_interval": 0.5,
                    "schedule_based_on": "resources",
                    "resource_ids": [(6, 0, table_res.ids)],
                    "manage_capacity": True,
                    "allow_guests": True,
                    "location_id": company_partner.id if company_partner else False,
                    "event_videocall_source": False,
                }
            )
        elif template_key == "book_resource":
            res_set = self.env["appointment.resource"].search([], limit=4)
            if not res_set:
                res_set = self.env["appointment.resource"].create(
                    [
                        {"name": _("Resource 1"), "capacity": 1, "sequence": 1},
                    ]
                )
            vals.update(
                {
                    "name": _("Book a Resource"),
                    "appointment_duration": 1.0,
                    "slot_creation_interval": 1.0,
                    "schedule_based_on": "resources",
                    "resource_ids": [(6, 0, res_set.ids)],
                    "manage_capacity": False,
                    "location_id": company_partner.id if company_partner else False,
                    "event_videocall_source": False,
                }
            )
        else:
            return {
                "type": "ir.actions.act_window",
                "name": _("New Appointment"),
                "res_model": "appointment.type",
                "view_mode": "form",
                "views": [[False, "form"]],
                "target": "current",
            }

        app_type = self.create(vals)
        return app_type.action_open_form()

    def action_open_form(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "appointment.type",
            "res_id": self.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }

    def action_share_invite(self):
        view_id = self.env.ref("appointment.appointment_invite_view_form").id
        action = {
            "type": "ir.actions.act_window",
            "name": _("Create a Share Link"),
            "res_model": "appointment.invite",
            "view_mode": "form",
            "view_id": view_id,
            "views": [[view_id, "form"]],
            "target": "new",
            "context": {
                "default_appointment_type_ids": [(6, 0, self.ids)],
            },
        }
        return action

    def action_customer_preview(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/appointment/{self.id}",
            "target": "new",
        }

    def action_calendar_meetings(self):
        self.ensure_one()
        action = self._get_schedule_action()
        action["domain"] = [("appointment_type_id", "=", self.id)]
        action["context"] = {
            "default_appointment_type_id": self.id,
            "search_default_appointment_type_id": self.id,
        }
        return action

    def action_calendar_event_view_request(self):
        self.ensure_one()
        action = self._get_schedule_action()
        action["domain"] = [
            ("appointment_type_id", "=", self.id),
            ("appointment_status", "=", "request"),
        ]
        action["context"] = {
            "default_appointment_type_id": self.id,
            "search_default_status_request": 1,
        }
        return action

    def action_calendar_event_view_today(self):
        self.ensure_one()
        action = self._get_schedule_action()
        action["domain"] = [("appointment_type_id", "=", self.id)]
        ctx = {"default_appointment_type_id": self.id}
        next_ev = (
            self.env["calendar.event"]
            .sudo()
            .search(
                [
                    ("appointment_type_id", "=", self.id),
                    ("active", "=", True),
                    ("stop", ">=", fields.Datetime.now()),
                ],
                order="start asc",
                limit=1,
            )
        )
        if next_ev and next_ev.start:
            ctx["initial_date"] = fields.Datetime.to_string(next_ev.start)
        action["context"] = ctx
        return action

    def _get_schedule_action(self):
        self.ensure_one()
        xmlid = (
            "appointment.calendar_event_action_view_bookings_resources"
            if self.schedule_based_on == "resources"
            else "appointment.calendar_event_action_view_bookings_users"
        )
        return self.env["ir.actions.act_window"]._for_xml_id(xmlid)

    @api.model
    def action_calendar_meetings_resources_all(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "appointment.calendar_event_action_view_bookings_resources"
        )

    @api.model
    def action_calendar_meetings_users_all(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "appointment.calendar_event_action_view_bookings_users"
        )

    def action_edit_custom_slots(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("calendar.action_calendar_event")
        action["context"] = {
            "appointment_slot_edit_type_id": self.id,
            "default_appointment_type_id": self.id,
        }
        return action

    def action_clone_last_slots(self):
        self.ensure_one()
        last_slot = self.slot_ids[-1:]
        if last_slot:
            last_slot.action_clone_last_slot()

    def action_appointment_leaves(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Closing Days"),
            "res_model": "appointment.leave",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("id", "in", self.appointment_leave_ids.ids)],
            "context": {
                "default_appointment_type_ids": [(6, 0, [self.id])],
                "default_leave_type": "appointments",
            },
        }

    def action_open_ratings(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "appointment.rating_rating_action_appointment"
        )
        action["domain"] = [
            ("parent_res_model", "=", "appointment.type"),
            ("parent_res_id", "=", self.id),
            ("consumed", "=", True),
        ]
        return action

    def action_view_shared_links(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Shared Links"),
            "res_model": "appointment.invite",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("appointment_type_ids", "in", [self.id])],
            "context": {"default_appointment_type_ids": [(6, 0, [self.id])]},
        }

    def action_view_resources(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Resources"),
            "res_model": "appointment.resource",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("id", "in", self.resource_ids.ids)],
            "context": {"default_appointment_type_ids": [(6, 0, [self.id])]},
        }
