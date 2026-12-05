# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from collections import defaultdict
from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.intervals import Intervals

LEAVE_TYPE_SELECTION = [
    ("appointments", "Appointments"),
    ("resources", "Resources"),
    ("users", "Users"),
]


class AppointmentLeave(models.Model):
    _name = "appointment.leave"
    _description = "Appointment Closing Day"
    _order = "date_from, id"

    def _default_date_from(self):
        tz_name = self.env.user.tz or "UTC"
        user_tz = ZoneInfo(tz_name)
        local_now = datetime.now(user_tz)
        local_start = datetime.combine(local_now.date(), time(0, 0, 0), tzinfo=user_tz)
        return local_start.astimezone(UTC).replace(tzinfo=None)

    def _default_date_to(self):
        tz_name = self.env.user.tz or "UTC"
        user_tz = ZoneInfo(tz_name)
        local_now = datetime.now(user_tz)
        local_end = datetime.combine(local_now.date(), time(23, 59, 59), tzinfo=user_tz)
        return local_end.astimezone(UTC).replace(tzinfo=None)

    leave_type = fields.Selection(
        LEAVE_TYPE_SELECTION,
        string="Scope",
        required=True,
        default="appointments",
    )
    leave_reason = fields.Char(string="Reason")
    date_from = fields.Datetime(
        string="Start Date",
        required=True,
        default=_default_date_from,
    )
    date_to = fields.Datetime(
        string="End Date",
        required=True,
        default=_default_date_to,
    )
    appointment_type_ids = fields.Many2many(
        "appointment.type",
        "appointment_leave_appointment_type_rel",
        "appointment_leave_id",
        "appointment_type_id",
        string="Appointments",
    )
    resource_ids = fields.Many2many(
        "appointment.resource",
        "appointment_leave_appointment_resource_rel",
        "appointment_leave_id",
        "appointment_resource_id",
        string="Resources",
    )
    user_ids = fields.Many2many(
        "res.users",
        "appointment_leave_res_users_rel",
        "appointment_leave_id",
        "res_users_id",
        string="Users",
    )
    appointment_type_domain = fields.Char(
        string="Appointment Type Domain",
        compute="_compute_dynamic_domains",
    )
    resource_domain = fields.Char(
        string="Resource Domain",
        compute="_compute_dynamic_domains",
    )
    user_domain = fields.Char(
        string="User Domain",
        compute="_compute_dynamic_domains",
    )
    has_appointment_type_tz_mismatch = fields.Boolean(
        string="Timezone Mismatch",
        compute="_compute_has_appointment_type_tz_mismatch",
    )

    @api.depends("leave_reason", "leave_type", "date_from", "date_to")
    def _compute_display_name(self):
        labels = dict(LEAVE_TYPE_SELECTION)
        for leave in self:
            if leave.leave_reason:
                leave.display_name = leave.leave_reason
            else:
                scope_label = labels.get(leave.leave_type, "Closing Day")
                leave.display_name = f"{scope_label} Closing Day"

    @api.depends("leave_type", "appointment_type_ids", "resource_ids", "user_ids")
    def _compute_dynamic_domains(self):
        for leave in self:
            if leave.leave_type == "resources":
                app_dom = [("schedule_based_on", "=", "resources")]
                if leave.resource_ids:
                    app_dom.append(("resource_ids", "in", leave.resource_ids.ids))
                res_dom = (
                    [("appointment_type_ids", "in", leave.appointment_type_ids.ids)]
                    if leave.appointment_type_ids
                    else []
                )
                usr_dom = []
            elif leave.leave_type == "users":
                app_dom = [("schedule_based_on", "=", "users")]
                if leave.user_ids:
                    app_dom.append(("staff_user_ids", "in", leave.user_ids.ids))
                res_dom = []
                usr_dom = (
                    [("appointment_type_ids", "in", leave.appointment_type_ids.ids)]
                    if leave.appointment_type_ids
                    else [("share", "=", False)]
                )
            else:
                app_dom = []
                res_dom = []
                usr_dom = [("share", "=", False)]
            leave.appointment_type_domain = json.dumps(app_dom)
            leave.resource_domain = json.dumps(res_dom)
            leave.user_domain = json.dumps(usr_dom)

    @api.depends("appointment_type_ids.appointment_tz")
    def _compute_has_appointment_type_tz_mismatch(self):
        user_tz = self.env.user.tz or "UTC"
        for leave in self:
            tzs = set(leave.appointment_type_ids.mapped("appointment_tz"))
            leave.has_appointment_type_tz_mismatch = any(t and t != user_tz for t in tzs)

    @api.onchange("leave_type")
    def _onchange_leave_type(self):
        if self.leave_type == "appointments":
            self.resource_ids = False
            self.user_ids = False
        elif self.leave_type == "resources":
            self.user_ids = False
            self.appointment_type_ids = self.appointment_type_ids.filtered(
                lambda a: a.schedule_based_on == "resources"
            )
        elif self.leave_type == "users":
            self.resource_ids = False
            self.appointment_type_ids = self.appointment_type_ids.filtered(
                lambda a: a.schedule_based_on == "users"
            )

    @api.constrains("date_from", "date_to")
    def _check_dates(self):
        for leave in self:
            if leave.date_from and leave.date_to and leave.date_from > leave.date_to:
                raise ValidationError(_("Closing day end date must be after start date."))

    @api.constrains("leave_type", "appointment_type_ids", "resource_ids", "user_ids")
    def _check_scope_consistency(self):
        for leave in self:
            if leave.leave_type == "appointments":
                if leave.resource_ids or leave.user_ids:
                    raise ValidationError(
                        _("Appointment-scoped closing days cannot specify resources or users.")
                    )
            elif leave.leave_type == "resources":
                if not leave.resource_ids:
                    raise ValidationError(
                        _("Resource-scoped closing days require at least one resource.")
                    )
                if leave.user_ids:
                    raise ValidationError(
                        _("Resource-scoped closing days cannot also target users.")
                    )
                if leave.appointment_type_ids:
                    wrong = leave.appointment_type_ids.filtered(
                        lambda a: a.schedule_based_on != "resources"
                    )
                    if wrong:
                        raise ValidationError(
                            _("Selected appointment types must be resource-based.")
                        )
                    allowed_res = leave.appointment_type_ids.mapped("resource_ids")
                    if allowed_res and not (leave.resource_ids & allowed_res):
                        raise ValidationError(
                            _("Selected resources must belong to the chosen appointment types.")
                        )
            elif leave.leave_type == "users":
                if not leave.user_ids:
                    raise ValidationError(
                        _("User-scoped closing days require at least one staff user.")
                    )
                if leave.resource_ids:
                    raise ValidationError(
                        _("User-scoped closing days cannot also target resources.")
                    )
                if leave.appointment_type_ids:
                    wrong = leave.appointment_type_ids.filtered(
                        lambda a: a.schedule_based_on != "users"
                    )
                    if wrong:
                        raise ValidationError(_("Selected appointment types must be user-based."))
                    allowed_users = leave.appointment_type_ids.mapped("staff_user_ids")
                    if allowed_users and not (leave.user_ids & allowed_users):
                        raise ValidationError(
                            _("Selected users must belong to the chosen appointment types.")
                        )

    @api.model
    def _get_appointment_leave_intervals(
        self,
        start_dt,
        end_dt,
        appointment_type=None,
        resources=None,
        users=None,
    ):
        """Return ``{entity_id: Intervals}`` of UTC-aware closing intervals.

        Covers global appointment closing days, appointment-type-scoped closing days,
        and entity-specific closing days for the provided ``resources`` or ``users``.
        """
        start_aware = (
            start_dt.replace(tzinfo=UTC) if start_dt.tzinfo is None else start_dt.astimezone(UTC)
        )
        end_aware = end_dt.replace(tzinfo=UTC) if end_dt.tzinfo is None else end_dt.astimezone(UTC)
        start_naive = start_aware.replace(tzinfo=None)
        end_naive = end_aware.replace(tzinfo=None)

        domain = [
            ("date_from", "<", end_naive),
            ("date_to", ">", start_naive),
        ]
        leaves = self.sudo().search(domain)
        raw_intervals = defaultdict(list)

        entities = resources if resources is not None else (users if users is not None else ())
        entity_ids = [e.id for e in entities]
        is_resource_mode = resources is not None

        for lv in leaves:
            if (
                appointment_type
                and lv.appointment_type_ids
                and appointment_type not in lv.appointment_type_ids
            ):
                continue
            lv_start = max(lv.date_from.replace(tzinfo=UTC), start_aware)
            lv_end = min(lv.date_to.replace(tzinfo=UTC), end_aware)
            if lv_start >= lv_end:
                continue
            if lv.leave_type == "appointments":
                for eid in entity_ids:
                    raw_intervals[eid].append((lv_start, lv_end, lv))
            elif lv.leave_type == "resources" and is_resource_mode:
                for res in lv.resource_ids:
                    if res.id in entity_ids:
                        raw_intervals[res.id].append((lv_start, lv_end, lv))
            elif lv.leave_type == "users" and not is_resource_mode:
                for usr in lv.user_ids:
                    if usr.id in entity_ids:
                        raw_intervals[usr.id].append((lv_start, lv_end, lv))

        return {eid: Intervals(raw_intervals.get(eid, [])) for eid in entity_ids}
