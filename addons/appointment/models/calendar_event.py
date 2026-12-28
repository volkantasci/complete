# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import UTC, datetime, time, timedelta

from markupsafe import Markup
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import email_normalize, html_sanitize, is_html_empty
from odoo.tools.intervals import Intervals

APPOINTMENT_STATUS_SELECTION = [
    ("request", "Request"),
    ("booked", "Booked"),
    ("attended", "Checked-In"),
    ("no_show", "No Show"),
    ("cancelled", "Cancelled"),
]


class CalendarEvent(models.Model):
    _name = "calendar.event"
    _inherit = ["rating.mixin", "calendar.event"]

    appointment_type_id = fields.Many2one(
        comodel_name="appointment.type",
        string="Appointment",
        index=True,
        tracking=True,
        ondelete="set null",
    )
    appointment_status = fields.Selection(
        selection=APPOINTMENT_STATUS_SELECTION,
        string="Appointment Status",
        compute="_compute_booking_status",
        readonly=False,
        store=True,
        tracking=True,
    )
    appointment_booker_id = fields.Many2one(
        "res.partner",
        string="Booked by",
        index=True,
    )
    appointment_invite_id = fields.Many2one(
        "appointment.invite",
        string="Appointment Invite",
        readonly=True,
        index=True,
        ondelete="set null",
    )
    appointment_answer_input_ids = fields.One2many(
        "appointment.answer.input",
        "calendar_event_id",
        string="Submitted Answers",
    )
    booking_line_ids = fields.One2many(
        "appointment.booking.line",
        "calendar_event_id",
        string="Booking Lines",
    )
    appointment_resource_ids = fields.Many2many(
        comodel_name="appointment.resource",
        relation="appointment_booking_line",
        column1="calendar_event_id",
        column2="appointment_resource_id",
        string="Allocated Resources",
        readonly=True,
        group_expand="_read_group_appointment_resource_ids",
    )
    resource_ids = fields.Many2many(
        comodel_name="appointment.resource",
        string="Booked Resources",
        compute="_compute_booked_resources",
        inverse="_inverse_resource_ids_or_capacity",
        search="_search_booked_resources",
        group_expand="_read_group_appointment_resource_ids",
    )
    total_capacity_reserved = fields.Integer(
        string="Total Capacity Reserved",
        compute="_compute_capacity_totals",
        inverse="_inverse_resource_ids_or_capacity",
        store=True,
        aggregator="sum",
    )
    total_capacity_used = fields.Integer(
        string="Total Capacity Used",
        compute="_compute_capacity_totals",
        store=True,
        aggregator="sum",
    )
    total_capacity_unassigned = fields.Integer(
        string="Missing Seats",
        compute="_compute_capacity_totals",
        store=True,
    )
    unavailable_resource_ids = fields.Many2many(
        comodel_name="appointment.resource",
        string="Unavailable Resources",
        compute="_compute_busy_resources",
    )
    videocall_redirection = fields.Char(
        string="Video Call Redirection",
        compute="_compute_video_redirect_url",
    )
    appointment_fields_can_edit = fields.Boolean(
        string="Can Edit Appointment Fields",
        compute="_compute_appointment_fields_can_edit",
    )
    require_appointment_feedback_mail = fields.Boolean(
        string="Feedback Email Pending",
        default=False,
    )
    appointment_type_schedule_based_on = fields.Selection(
        related="appointment_type_id.schedule_based_on",
        string="Appointment Schedule Mode",
        readonly=True,
    )
    appointment_type_manage_capacity = fields.Boolean(
        related="appointment_type_id.manage_capacity",
        string="Appointment Manages Capacity",
        readonly=True,
    )
    appointment_type_staff_user_ids = fields.Many2many(
        related="appointment_type_id.staff_user_ids",
        string="Appointment Staff Users",
        readonly=True,
    )
    appointment_gantt_color = fields.Integer(
        string="Gantt Color Index",
        compute="_compute_appointment_gantt_color",
    )

    _check_appointment_not_draft = models.Constraint(
        "CHECK(appointment_type_id IS NULL OR NOT is_draft)",
        "Appointment bookings cannot remain in draft state.",
    )

    @api.depends("appointment_type_id", "active")
    def _compute_booking_status(self):
        for ev in self:
            if not ev.appointment_type_id:
                ev.appointment_status = False
            elif not ev.active:
                ev.appointment_status = "cancelled"
            elif not ev.appointment_status or ev.appointment_status == "cancelled":
                ev.appointment_status = "booked"

    @api.depends("booking_line_ids.appointment_resource_id")
    def _compute_booked_resources(self):
        for ev in self:
            ev.resource_ids = ev.booking_line_ids.mapped("appointment_resource_id")

    def _search_booked_resources(self, operator, value):
        return [("booking_line_ids.appointment_resource_id", operator, value)]

    @api.depends(
        "booking_line_ids",
        "booking_line_ids.capacity_reserved",
        "booking_line_ids.capacity_used",
        "booking_line_ids.appointment_resource_id",
        "appointment_type_id.schedule_based_on",
    )
    def _compute_capacity_totals(self):
        for event in self:
            lines = event.booking_line_ids
            if lines:
                event.total_capacity_reserved = sum(lines.mapped("capacity_reserved"))
                event.total_capacity_used = sum(lines.mapped("capacity_used"))
                if event.appointment_type_id.schedule_based_on == "resources":
                    event.total_capacity_unassigned = sum(
                        ln.capacity_reserved for ln in lines if not ln.appointment_resource_id
                    )
                else:
                    event.total_capacity_unassigned = 0
            elif event.appointment_type_id:
                event.total_capacity_reserved = 1
                event.total_capacity_used = 1
                event.total_capacity_unassigned = 0
            else:
                event.total_capacity_reserved = 0
                event.total_capacity_used = 0
                event.total_capacity_unassigned = 0

    def _inverse_resource_ids_or_capacity(self):
        BookingLine = self.env["appointment.booking.line"]
        for event in self:
            if not event.appointment_type_id:
                continue
            desired_resources = event.resource_ids
            desired_capacity = max(event.total_capacity_reserved or 1, 0)
            existing_lines = event.booking_line_ids
            if event.appointment_type_id.schedule_based_on != "resources":
                if existing_lines:
                    existing_lines[0].capacity_reserved = desired_capacity
                    if len(existing_lines) > 1:
                        existing_lines[1:].unlink()
                else:
                    BookingLine.create(
                        {
                            "calendar_event_id": event.id,
                            "capacity_reserved": desired_capacity,
                        }
                    )
                continue

            # Rebuild resource booking lines cleanly, preserving unassigned overflow if any
            existing_lines.unlink()
            if not desired_resources:
                if desired_capacity > 0:
                    BookingLine.create(
                        {
                            "calendar_event_id": event.id,
                            "appointment_resource_id": False,
                            "capacity_reserved": desired_capacity,
                        }
                    )
                continue

            manage_cap = event.appointment_type_id.manage_capacity
            remaining = desired_capacity
            ordered = desired_resources.sorted(key=lambda r: (r.sequence, r.id))
            vals_list = []
            for res in ordered:
                if manage_cap:
                    take = min(remaining, res.capacity) if remaining > 0 else 0
                    if take <= 0 and not vals_list:
                        take = 1
                    remaining = max(remaining - take, 0)
                else:
                    take = 1
                    remaining = max(remaining - 1, 0)
                vals_list.append(
                    {
                        "calendar_event_id": event.id,
                        "appointment_resource_id": res.id,
                        "capacity_reserved": max(take, 1),
                    }
                )
            if manage_cap and remaining > 0:
                # Overbooking beyond assigned resource capacity (R9) -> unassigned line
                if not BookingLine.has_access("create"):
                    raise AccessError(_("You do not have permission to overbook beyond capacity."))
                vals_list.append(
                    {
                        "calendar_event_id": event.id,
                        "appointment_resource_id": False,
                        "capacity_reserved": remaining,
                    }
                )
            BookingLine.create(vals_list)

    @api.depends("appointment_type_id", "start", "stop", "resource_ids")
    def _compute_busy_resources(self):
        for ev in self:
            if (
                not ev.appointment_type_id
                or ev.appointment_type_id.schedule_based_on != "resources"
                or not ev.start
                or not ev.stop
            ):
                ev.unavailable_resource_ids = False
                continue
            all_res = ev.appointment_type_id.resource_ids
            rem_cap = ev.appointment_type_id._get_resources_remaining_capacity(
                all_res, ev.start, ev.stop
            )
            ev.unavailable_resource_ids = all_res.filtered(
                lambda r, rc=rem_cap, rec=ev: rc.get(r.id, 0) <= 0 and r not in rec.resource_ids
            )

    @api.depends("videocall_location", "access_token")
    def _compute_video_redirect_url(self):
        for ev in self:
            if ev.videocall_location and ev.access_token:
                base_url = ev.get_base_url().rstrip("/")
                ev.videocall_redirection = f"{base_url}/calendar/videocall/{ev.access_token}"
            else:
                ev.videocall_redirection = False

    @api.depends("appointment_type_id.schedule_based_on")
    @api.depends_context("uid")
    def _compute_user_can_edit(self):
        """Appointment users can edit resource-based appointment events (R51)."""
        super()._compute_user_can_edit()
        is_appt_user = self.env.user.has_group("appointment.group_appointment_user")
        if not is_appt_user:
            return
        for event in self:
            if event.appointment_type_id.schedule_based_on == "resources":
                event.user_can_edit = True

    def _compute_appointment_fields_can_edit(self):
        is_appt_user = self.env.user.has_group("appointment.group_appointment_user")
        for event in self:
            event.appointment_fields_can_edit = bool(is_appt_user and event.user_can_edit)

    @api.depends("appointment_status")
    def _compute_appointment_gantt_color(self):
        color_map = {
            "request": 4,
            "booked": 4,
            "attended": 10,
            "no_show": 1,
            "cancelled": 1,
        }
        for event in self:
            event.appointment_gantt_color = color_map.get(event.appointment_status, 4)

    @api.constrains("appointment_type_id", "appointment_status", "booking_line_ids")
    def _check_appointment_consistency(self):
        for event in self:
            if not event.appointment_type_id:
                if event.appointment_status:
                    raise ValidationError(
                        _(
                            "Appointment status cannot be set on a meeting "
                            "without an Appointment Type."
                        )
                    )
                if event.booking_line_ids.mapped("appointment_resource_id"):
                    raise ValidationError(
                        _("Appointment resources cannot be assigned without an Appointment Type.")
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("appointment_type_id"):
                vals["is_draft"] = False
                if vals.get("appointment_status") == "cancelled":
                    vals["active"] = False
                elif vals.get("active") is False:
                    vals["appointment_status"] = "cancelled"
                elif not vals.get("appointment_status"):
                    vals["appointment_status"] = "booked"
        events = super().create(vals_list)
        for ev in events:
            if (
                ev.appointment_type_id
                and ev.appointment_type_id.event_videocall_source == "discuss"
            ):
                if not ev.videocall_location:
                    ev.sudo()._set_discuss_videocall_location()
            if ev.appointment_type_id and ev.appointment_status == "attended":
                if ev.appointment_type_id.feedback_mail_template_id:
                    ev.require_appointment_feedback_mail = True
        return events

    def write(self, vals):
        prev_status = {ev.id: ev.appointment_status for ev in self}
        prev_active = {ev.id: ev.active for ev in self}

        write_vals = dict(vals)
        if write_vals.get("appointment_status") == "cancelled" and "active" not in write_vals:
            write_vals["active"] = False
        elif write_vals.get("active") is False and "appointment_status" not in write_vals:
            if any(ev.appointment_type_id for ev in self):
                write_vals["appointment_status"] = "cancelled"
        elif write_vals.get("active") is True and "appointment_status" not in write_vals:
            if any(ev.appointment_type_id and ev.appointment_status == "cancelled" for ev in self):
                write_vals["appointment_status"] = "booked"
        elif (
            "appointment_status" in write_vals
            and write_vals["appointment_status"] in ("request", "booked", "attended", "no_show")
            and "active" not in write_vals
            and any(not ev.active for ev in self)
        ):
            write_vals["active"] = True

        res = super().write(write_vals)

        now = fields.Datetime.now()
        for ev in self:
            if not ev.appointment_type_id:
                continue
            old_st = prev_status.get(ev.id)
            old_act = prev_active.get(ev.id)
            new_st = ev.appointment_status
            if new_st == "attended" and old_st != "attended":
                if ev.appointment_type_id.feedback_mail_template_id:
                    super(CalendarEvent, ev).write({"require_appointment_feedback_mail": True})
            if (old_st != "cancelled" or old_act) and (new_st == "cancelled" or not ev.active):
                ev._handle_appointment_cancelled(now)
            elif old_st == "cancelled" and new_st in ("booked", "request") and ev.active:
                ev.message_post(body=_("Appointment re-booked."))
        return res

    def _handle_appointment_cancelled(self, now):
        self.ensure_one()
        if self.env.context.get("appointment_skip_cancel_side_effects"):
            return
        cancel_partner = self.env.context.get("appointment_cancel_partner_name")
        subtype = self.env.ref("appointment.mt_calendar_event_canceled", raise_if_not_found=False)
        body = (
            _("Appointment cancelled by %(name)s.", name=cancel_partner)
            if cancel_partner
            else _("Appointment cancelled.")
        )
        self.message_post(body=body, subtype_id=subtype.id if subtype else False)
        template = self.appointment_type_id.canceled_mail_template_id
        if (
            template
            and self.start
            and self.start > now
            and not self.env.context.get("appointment_skip_cancel_mail")
            and not self.env["ir.config_parameter"].sudo().get_bool("calendar.block_mail")
        ):
            template.sudo().send_mail(self.id, force_send=False)

    # ------------------------------------------------------------------
    # Status Lifecycle Actions
    # ------------------------------------------------------------------

    def action_set_appointment_booked(self):
        self.write({"appointment_status": "booked", "active": True})

    def action_set_appointment_attended(self):
        self.write({"appointment_status": "attended", "active": True})

    def action_set_appointment_no_show(self):
        self.write({"appointment_status": "no_show", "active": True})

    def action_set_appointment_cancelled(self):
        self.write({"appointment_status": "cancelled", "active": False})

    def action_cancel_meeting(self, partner_ids=None):
        """Cancel appointment booking (used by public cancellation route and UI)."""
        partner_name = False
        if partner_ids:
            partners = self.env["res.partner"].sudo().browse(partner_ids)
            partner_name = ", ".join(partners.mapped("name"))
        self.with_context(appointment_cancel_partner_name=partner_name).write(
            {
                "appointment_status": "cancelled",
                "active": False,
            }
        )

    # ------------------------------------------------------------------
    # Rating & Feedback Cron (A4)
    # ------------------------------------------------------------------

    def _rating_get_parent_field_name(self):
        return "appointment_type_id"

    def _rating_get_partner(self):
        if self.appointment_booker_id:
            return self.appointment_booker_id
        return super()._rating_get_partner()

    def _rating_get_operator(self):
        if self.user_id and self.user_id.partner_id:
            return self.user_id.partner_id
        return super()._rating_get_operator()

    @api.model
    def _cron_send_feedback_emails(self):
        cutoff = fields.Datetime.now() - timedelta(days=1)
        batch_limit = 500
        events = self.search(
            [
                ("active", "=", True),
                ("appointment_status", "=", "attended"),
                ("require_appointment_feedback_mail", "=", True),
                ("appointment_booker_id", "!=", False),
                ("appointment_type_id.feedback_mail_template_id", "!=", False),
                ("stop", "<=", cutoff),
            ],
            limit=batch_limit,
        )
        for ev in events:
            template = ev.appointment_type_id.feedback_mail_template_id
            lang = ev.appointment_booker_id.lang or self.env.lang
            ev.rating_send_request(template, lang=lang, force_send=False)
            ev.require_appointment_feedback_mail = False
        if len(events) >= batch_limit:
            cron = self.env.ref(
                "appointment.ir_cron_appointment_send_feedback_emails",
                raise_if_not_found=False,
            )
            if cron:
                cron._trigger()

    # ------------------------------------------------------------------
    # Customer / Partner Helpers & Chatter Notification
    # ------------------------------------------------------------------

    @api.model
    def _find_or_create_partners(self, emails_list):
        """Resolve existing partners by normalized email or create new contacts."""
        Partner = self.env["res.partner"].sudo()
        result = Partner.browse()
        for raw_email in emails_list:
            normalized = email_normalize(raw_email)
            if not normalized:
                continue
            partner = Partner.search([("email_normalized", "=", normalized)], limit=1)
            if not partner:
                partner = Partner.create(
                    {
                        "name": normalized.split("@")[0].replace(".", " ").title(),
                        "email": normalized,
                    }
                )
            result |= partner
        return result

    def _post_appointment_booking_chatter(self):
        """Post the rich booking notification card into the meeting chatter."""
        template = self.env.ref(
            "appointment.appointment_booking_mail_template",
            raise_if_not_found=False,
        )
        for ev in self:
            if not ev.appointment_type_id:
                continue
            subtype_xmlid = (
                "appointment.mt_calendar_event_booked"
                if ev.appointment_status == "booked"
                else "appointment.mt_calendar_event_requested"
            )
            subtype = self.env.ref(subtype_xmlid, raise_if_not_found=False)
            if template:
                body = template.sudo()._render_field("body_html", [ev.id], compute_lang=True)[ev.id]
                subject = template.sudo()._render_field("subject", [ev.id], compute_lang=True)[
                    ev.id
                ]
            else:
                body = Markup("<p>%s</p>") % _("Appointment scheduled.")
                subject = ev.name
            ev.sudo().message_post(
                body=Markup(body),
                subject=subject,
                subtype_id=subtype.id if subtype else False,
                message_type="notification",
            )

    def _get_customer_description(self):
        base = super()._get_customer_description()
        if not self.appointment_type_id:
            return base
        parts = []
        if base:
            parts.append(base)
        if not is_html_empty(self.appointment_type_id.message_confirmation):
            parts.append(html_sanitize(self.appointment_type_id.message_confirmation))
        if self.videocall_redirection:
            parts.append(
                Markup('<p><a href="%s">%s</a></p>')
                % (self.videocall_redirection, _("Join online appointment"))
            )
        return Markup("<br/>").join(parts)

    def _get_customer_summary(self):
        if self.appointment_type_id:
            return self.name or self.appointment_type_id.name
        return super()._get_customer_summary()

    def _track_template_parameters(self, changes):
        return super()._track_template_parameters(changes)

    # ------------------------------------------------------------------
    # Gantt Integration (Resources & Staff Schedule Views)
    # ------------------------------------------------------------------

    @api.model
    def _read_group_appointment_resource_ids(self, resources, domain):
        """Expand Gantt resource rows to show all configured resources in sequence order."""
        app_type_id = self.env.context.get("default_appointment_type_id")
        if app_type_id:
            app_type = self.env["appointment.type"].browse(app_type_id)
            if app_type.exists() and app_type.resource_ids:
                return app_type.resource_ids.sorted(key=lambda r: (r.sequence, r.id))
        return self.env["appointment.resource"].search([], order="sequence, id")

    def _read_group_groupby(self, groupby_spec, query):
        if groupby_spec == "resource_ids":
            groupby_spec = "appointment_resource_ids"
        return super()._read_group_groupby(groupby_spec, query)

    @api.model
    @api.readonly
    def get_gantt_data(
        self,
        domain,
        groupby,
        read_specification,
        limit=None,
        offset=0,
        unavailability_fields=None,
        progress_bar_fields=None,
        start_date=None,
        stop_date=None,
        scale=None,
    ):
        groupby = list(groupby or [])
        if "resource_ids" in groupby or "appointment_resource_ids" in groupby:
            return self._get_resource_gantt_data(
                domain,
                groupby,
                read_specification,
                limit,
                offset,
                unavailability_fields,
                progress_bar_fields,
                start_date,
                stop_date,
                scale,
            )
        return super().get_gantt_data(
            domain,
            groupby,
            read_specification,
            limit=limit,
            offset=offset,
            unavailability_fields=unavailability_fields,
            progress_bar_fields=progress_bar_fields,
            start_date=start_date,
            stop_date=stop_date,
            scale=scale,
        )

    def _get_resource_gantt_data(
        self,
        domain,
        groupby,
        read_specification,
        limit,
        offset,
        unavailability_fields,
        progress_bar_fields,
        start_date,
        stop_date,
        scale,
    ):
        group_field = "resource_ids" if "resource_ids" in groupby else "appointment_resource_ids"
        events = self.search(domain, order="start asc, id asc")
        all_resources = self._read_group_appointment_resource_ids(
            self.env["appointment.resource"], domain
        )

        # Build Unassigned row first (False), followed by all configured resources
        by_res = {False: []}
        for res in all_resources:
            by_res[res.id] = []

        for ev in events:
            assigned_res = ev.booking_line_ids.mapped("appointment_resource_id")
            has_unassigned = not assigned_res or any(
                not ln.appointment_resource_id for ln in ev.booking_line_ids
            )
            if has_unassigned:
                by_res[False].append(ev.id)
            for res in assigned_res:
                if res.id not in by_res:
                    by_res[res.id] = []
                by_res[res.id].append(ev.id)

        groups = [{group_field: False, "__record_ids": by_res[False]}]
        for res in all_resources:
            groups.append(
                {
                    group_field: (res.id, res.display_name),
                    "__record_ids": by_res.get(res.id, []),
                }
            )
        length = len(groups)
        if limit:
            groups = groups[offset : offset + limit]

        start = fields.Datetime.to_datetime(start_date)
        stop = fields.Datetime.to_datetime(stop_date)
        unavailabilities = {
            name: self._gantt_unavailability(
                name, self._tl_group_value_ids(groups, name), start, stop, scale
            )
            for name in unavailability_fields or ()
        }
        progress_bars = {
            name: self._gantt_progress_bar(
                name, self._tl_group_value_ids(groups, name), start, stop
            )
            for name in progress_bar_fields or ()
        }
        return {
            "groups": groups,
            "records": events.web_read(read_specification),
            "length": length,
            "unavailabilities": unavailabilities,
            "progress_bars": progress_bars,
        }

    @api.model
    def _gantt_unavailability(self, group_field, record_ids, period_start, period_stop, scale_name):
        if not period_start or not period_stop or not record_ids:
            return super()._gantt_unavailability(
                group_field, record_ids, period_start, period_stop, scale_name
            )
        if group_field in ("resource_ids", "appointment_resource_ids"):
            resources = self.env["appointment.resource"].browse(record_ids)
            return self._gantt_resource_unavailability(resources, period_start, period_stop)
        if group_field in ("partner_ids", "user_id"):
            return self._gantt_staff_unavailability(
                group_field, record_ids, period_start, period_stop
            )
        return super()._gantt_unavailability(
            group_field, record_ids, period_start, period_stop, scale_name
        )

    def _gantt_resource_unavailability(self, resources, period_start, period_stop):
        leave_map = self.env["appointment.leave"]._get_appointment_leave_intervals(
            period_start, period_stop, resources=resources
        )
        start_aware = period_start.replace(tzinfo=UTC)
        stop_aware = period_stop.replace(tzinfo=UTC)
        full_interval = Intervals([(start_aware, stop_aware, self.env["appointment.resource"])])

        result = {}
        for res in resources:
            unavail = Intervals(leave_map.get(res.id, ()))
            # Compute open slot intervals from appointment types linked to this resource
            app_types = res.appointment_type_ids.filtered(lambda a: a.active)
            if app_types:
                open_parts = []
                for app_type in app_types:
                    app_tz = app_type._safe_zoneinfo(app_type.appointment_tz)
                    cur_day = start_aware.astimezone(app_tz).date()
                    last_day = stop_aware.astimezone(app_tz).date()
                    while cur_day <= last_day:
                        iso_wd = str(cur_day.isoweekday())
                        for slot in app_type.slot_ids:
                            if slot.slot_type == "recurring" and slot.weekday == iso_wd:
                                if (
                                    slot.restrict_to_resource_ids
                                    and res not in slot.restrict_to_resource_ids
                                ):
                                    continue
                                s_h, s_m = (
                                    int(slot.start_hour),
                                    int(round((slot.start_hour % 1) * 60)),
                                )
                                e_24 = slot._convert_end_hour_24_format(slot.end_hour)
                                e_h, e_m = int(e_24), int(round((e_24 % 1) * 60))
                                loc_s = datetime.combine(
                                    cur_day, time(s_h, min(s_m, 59)), tzinfo=app_tz
                                )
                                loc_e = (
                                    datetime.combine(
                                        cur_day + timedelta(days=1), time(0, 0), tzinfo=app_tz
                                    )
                                    if e_h >= 24
                                    else datetime.combine(
                                        cur_day, time(e_h, min(e_m, 59)), tzinfo=app_tz
                                    )
                                )
                                open_parts.append(
                                    (
                                        loc_s.astimezone(UTC),
                                        loc_e.astimezone(UTC),
                                        slot,
                                    )
                                )
                            elif (
                                slot.slot_type == "unique"
                                and slot.start_datetime
                                and slot.end_datetime
                            ):
                                if (
                                    slot.restrict_to_resource_ids
                                    and res not in slot.restrict_to_resource_ids
                                ):
                                    continue
                                open_parts.append(
                                    (
                                        slot.start_datetime.replace(tzinfo=UTC),
                                        slot.end_datetime.replace(tzinfo=UTC),
                                        slot,
                                    )
                                )
                        cur_day += timedelta(days=1)
                outside = full_interval - Intervals(open_parts)
                unavail = unavail | outside
            result[res.id] = [
                {
                    "start": fields.Datetime.to_string(s.astimezone(UTC).replace(tzinfo=None)),
                    "stop": fields.Datetime.to_string(e.astimezone(UTC).replace(tzinfo=None)),
                }
                for s, e, _ in unavail
                if s < e
            ]
        return result

    def _gantt_staff_unavailability(self, group_field, record_ids, period_start, period_stop):
        if group_field == "partner_ids":
            users = self.env["res.users"].sudo().search([("partner_id", "in", record_ids)])
            id_map = {u.id: u.partner_id.id for u in users}
        else:
            users = self.env["res.users"].sudo().browse(record_ids)
            id_map = {u.id: u.id for u in users}
        leave_map = self.env["appointment.leave"]._get_appointment_leave_intervals(
            period_start, period_stop, users=users
        )
        result = {}
        for usr in users:
            key = id_map[usr.id]
            intervals = leave_map.get(usr.id, ())
            result[key] = [
                {
                    "start": fields.Datetime.to_string(s.astimezone(UTC).replace(tzinfo=None)),
                    "stop": fields.Datetime.to_string(e.astimezone(UTC).replace(tzinfo=None)),
                }
                for s, e, _ in intervals
                if s < e
            ]
        return result
