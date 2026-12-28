# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import re
import secrets
import uuid
from datetime import timedelta
from urllib.parse import urlencode

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

SHORT_CODE_RE = re.compile(r"^[\w-]+$")


class AppointmentInvite(models.Model):
    _name = "appointment.invite"
    _description = "Appointment Invite Link"
    _order = "create_date desc, id desc"
    _rec_name = "short_code"

    def _default_access_token(self):
        return uuid.uuid4().hex

    access_token = fields.Char(
        string="Access Token",
        required=True,
        readonly=True,
        copy=False,
        default=_default_access_token,
    )
    short_code = fields.Char(
        string="Short Code",
        required=True,
        copy=False,
        default=lambda self: self._get_unique_short_code(),
    )
    short_code_format_warning = fields.Boolean(
        string="Short Code Format Warning",
        compute="_compute_short_code_warnings",
    )
    short_code_unique_warning = fields.Boolean(
        string="Short Code Unique Warning",
        compute="_compute_short_code_warnings",
    )
    disable_save_button = fields.Boolean(
        string="Disable Save Button",
        compute="_compute_short_code_warnings",
    )
    identical_config_id = fields.Many2one(
        "appointment.invite",
        string="Identical Existing Link",
        compute="_compute_identical_config_id",
    )
    base_book_url = fields.Char(
        string="Base Link URL",
        compute="_compute_book_url",
    )
    book_url = fields.Char(
        string="Share Link",
        compute="_compute_book_url",
    )
    redirect_url = fields.Char(
        string="Redirect URL",
        compute="_compute_target_redirect_url",
    )
    appointment_type_ids = fields.Many2many(
        comodel_name="appointment.type",
        relation="appointment_invite_appointment_type_rel",
        column1="appointment_invite_id",
        column2="appointment_type_id",
        string="Appointment Types",
        context={"active_test": False},
    )
    appointment_type_count = fields.Integer(
        string="Appointment Type Count",
        compute="_compute_linked_type_count",
        store=True,
    )
    appointment_type_info_msg = fields.Html(
        string="Appointment Type Info",
        compute="_compute_linked_type_summary",
    )
    schedule_based_on = fields.Char(
        string="Schedule Mode",
        compute="_compute_invite_schedule_mode",
    )
    suggested_staff_user_ids = fields.Many2many(
        comodel_name="res.users",
        string="Suggested Staff Users",
        compute="_compute_suggested_entities",
    )
    suggested_staff_user_count = fields.Integer(
        string="Suggested Staff Count",
        compute="_compute_suggested_entities",
    )
    suggested_resource_ids = fields.Many2many(
        comodel_name="appointment.resource",
        string="Suggested Resources",
        compute="_compute_suggested_entities",
    )
    suggested_resource_count = fields.Integer(
        string="Suggested Resource Count",
        compute="_compute_suggested_entities",
    )
    resources_choice = fields.Selection(
        selection=[
            ("current_user", "Me"),
            ("all_assigned_resources", "Any User"),
            ("specific_resources", "Specific Users"),
        ],
        string="Assign to",
        default="current_user",
    )
    resources_resource_choice = fields.Selection(
        selection=[
            ("all_assigned_resources", "Any Resource"),
            ("specific_resources", "Specific Resources"),
        ],
        string="Assign Resource",
        default="all_assigned_resources",
    )
    staff_user_ids = fields.Many2many(
        comodel_name="res.users",
        relation="appointment_invite_res_users_rel",
        column1="appointment_invite_id",
        column2="res_users_id",
        string="Users",
    )
    resource_ids = fields.Many2many(
        comodel_name="appointment.resource",
        relation="appointment_invite_appointment_resource_rel",
        column1="appointment_invite_id",
        column2="appointment_resource_id",
        string="Resources",
    )
    calendar_event_ids = fields.One2many(
        comodel_name="calendar.event",
        inverse_name="appointment_invite_id",
        string="Booked Meetings",
    )
    calendar_event_count = fields.Integer(
        string="Bookings Count",
        compute="_compute_booked_event_count",
    )

    _short_code_unique = models.Constraint(
        "UNIQUE(short_code)",
        "This short code is already used by another invitation link.",
    )

    @api.model
    def default_get(self, fields_list):
        defaults = super().default_get(fields_list)
        app_type_ids = self.env.context.get("default_appointment_type_ids")
        parsed_ids = []
        if isinstance(app_type_ids, list):
            for cmd in app_type_ids:
                if isinstance(cmd, int):
                    parsed_ids.append(cmd)
                elif isinstance(cmd, (list, tuple)):
                    if cmd[0] == 6 and len(cmd) >= 3:
                        parsed_ids.extend(cmd[2])
                    elif cmd[0] == 4 and len(cmd) >= 2:
                        parsed_ids.append(cmd[1])
        app_types = self.env["appointment.type"].with_context(active_test=False).browse(parsed_ids)

        if len(app_types) == 1:
            app_type = app_types[0]
            if app_type.schedule_based_on == "users":
                if self.env.user in app_type.staff_user_ids:
                    defaults.setdefault("resources_choice", "current_user")
                    defaults.setdefault("staff_user_ids", [(6, 0, [self.env.user.id])])
                else:
                    defaults.setdefault("resources_choice", "all_assigned_resources")
            else:
                defaults.setdefault("resources_resource_choice", "all_assigned_resources")
            existing = self._find_identical_config(
                appointment_type_ids=app_types.ids,
                staff_user_ids=self._extract_ids_from_cmd(defaults.get("staff_user_ids")),
                resource_ids=self._extract_ids_from_cmd(defaults.get("resource_ids")),
            )
            if existing:
                defaults["short_code"] = existing.short_code
            elif "short_code" in fields_list and not self.env.context.get(
                "default_short_code"
            ):
                token = defaults.get("access_token") or uuid.uuid4().hex
                defaults.setdefault("access_token", token)
                draft = self.new({"access_token": token})
                defaults["short_code"] = draft._get_unique_short_code(
                    appointment_type=app_type
                )
        elif "short_code" in fields_list and not defaults.get("short_code"):
            defaults["short_code"] = self._get_unique_short_code()
        return defaults

    @staticmethod
    def _extract_ids_from_cmd(cmds):
        if not cmds:
            return []
        ids = []
        for cmd in cmds:
            if isinstance(cmd, int):
                ids.append(cmd)
            elif isinstance(cmd, (list, tuple)):
                if cmd[0] == 6 and len(cmd) >= 3:
                    ids.extend(cmd[2])
                elif cmd[0] == 4 and len(cmd) >= 2:
                    ids.append(cmd[1])
        return sorted(set(ids))

    @api.model
    def _get_unique_short_code(self, short_code=None, appointment_type=None):
        """Return a unique short code for an invitation link (R50).

        Candidate priority: name-based code for the appointment type, then the
        explicit short code, then the invitation's current code, then the first
        eight characters of the access token (or a random eight-hex code).
        Uniqueness is checked against every link with elevated access and
        excluding the current record; on collision the candidate is suffixed
        with a hyphen and eight token characters (or a random eight-hex code).
        """
        invite = self[:1]
        token = (invite.access_token or "") if invite else ""
        origin_id = invite._origin.id if invite else 0
        # Only use a persisted/current code; reading short_code on a brand-new
        # record would trigger its default (the helper itself).
        current_code = (invite.short_code or "") if invite and origin_id else ""
        def _is_taken(code):
            domain = [("short_code", "=", code)]
            if origin_id:
                domain.append(("id", "!=", origin_id))
            return bool(self.sudo().search_count(domain))

        # The type's normalized name yields the bare code only while the type
        # has no invitation link visible to the user. Once links exist, the
        # name stays as the collision base so a further link becomes
        # <name>-<eight token characters>; explicit/current codes win over the
        # token prefix.
        candidate = None
        if appointment_type:
            slug = re.sub(
                r"[\s\-*]+", "-", (appointment_type.name or "").strip().lower()
            )
            if slug and SHORT_CODE_RE.match(slug):
                has_links = bool(
                    self.sudo().search_count(
                        [("appointment_type_ids", "in", appointment_type.ids)]
                    )
                )
                if not has_links:
                    candidate = slug
                elif not (short_code or current_code) and _is_taken(slug):
                    candidate = slug
        if not candidate:
            candidate = (
                short_code
                or current_code
                or (token[:8] if token else secrets.token_hex(4))
            )

        if _is_taken(candidate):
            base = candidate
            # The suffix uses the trailing eight characters of the invite's
            # access token (not the token prefix and never the whole token).
            suffix = token[-8:] if len(token) >= 8 else secrets.token_hex(4)
            candidate = f"{base}-{suffix}"
            while _is_taken(candidate):
                candidate = f"{base}-{secrets.token_hex(4)}"
        return candidate

    @api.model
    def _find_identical_config(self, appointment_type_ids, staff_user_ids=None, resource_ids=None):
        app_ids = sorted(set(appointment_type_ids or []))
        staff_ids = sorted(set(staff_user_ids or []))
        res_ids = sorted(set(resource_ids or []))
        if not app_ids:
            return self.browse()
        candidates = (
            self.sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("appointment_type_ids", "in", app_ids),
                    ("create_uid", "=", self.env.uid),
                ]
            )
        )
        for inv in candidates:
            inv_all = inv.with_context(active_test=False)
            if (
                sorted(inv_all.appointment_type_ids.ids) == app_ids
                and sorted(inv_all.staff_user_ids.ids) == staff_ids
                and sorted(inv_all.resource_ids.ids) == res_ids
            ):
                return inv
        return self.browse()

    @api.depends("appointment_type_ids", "staff_user_ids", "resource_ids")
    def _compute_identical_config_id(self):
        for invite in self:
            existing = self._find_identical_config(
                invite.appointment_type_ids.ids,
                invite.staff_user_ids.ids,
                invite.resource_ids.ids,
            )
            if existing and existing.id != invite._origin.id:
                invite.identical_config_id = existing
            else:
                invite.identical_config_id = False

    @api.depends("short_code", "identical_config_id")
    def _compute_short_code_warnings(self):
        for invite in self:
            code = (invite.short_code or "").strip()
            bad_format = not code or not bool(SHORT_CODE_RE.match(code))
            duplicate = False
            if not bad_format:
                domain = [("short_code", "=", code)]
                if invite._origin.id:
                    domain.append(("id", "!=", invite._origin.id))
                matches = self.sudo().search(domain)
                if matches:
                    if invite.identical_config_id and matches == invite.identical_config_id:
                        duplicate = False
                    else:
                        duplicate = True
            invite.short_code_format_warning = bad_format
            invite.short_code_unique_warning = duplicate
            invite.disable_save_button = bad_format or duplicate

    @api.depends("short_code")
    def _compute_book_url(self):
        for invite in self:
            base_url = invite.get_base_url().rstrip("/")
            invite.base_book_url = f"{base_url}/book/"
            invite.book_url = f"{base_url}/book/{invite.short_code or ''}"

    @api.depends("appointment_type_ids", "staff_user_ids", "resource_ids", "access_token")
    def _compute_target_redirect_url(self):
        for inv in self:
            params = inv._get_redirect_url_parameters()
            types = inv.appointment_type_ids
            path = f"/appointment/{types[0].id}" if len(types) == 1 else "/appointment"
            query = urlencode(params)
            inv.redirect_url = f"{path}?{query}" if query else path

    @api.depends("appointment_type_ids")
    def _compute_linked_type_count(self):
        for inv in self:
            inv.appointment_type_count = len(inv.appointment_type_ids)

    @api.depends("appointment_type_ids", "appointment_type_ids.name")
    def _compute_linked_type_summary(self):
        for inv in self:
            types = inv.appointment_type_ids
            inv.appointment_type_info_msg = (
                f"<span>{', '.join(types.mapped('name'))}</span>" if types else ""
            )

    @api.depends("appointment_type_ids.schedule_based_on")
    def _compute_invite_schedule_mode(self):
        for inv in self:
            types = inv.appointment_type_ids
            inv.schedule_based_on = types.schedule_based_on if len(types) == 1 else False

    @api.depends("appointment_type_ids.staff_user_ids", "appointment_type_ids.resource_ids")
    def _compute_suggested_entities(self):
        for invite in self:
            if len(invite.appointment_type_ids) == 1:
                app_type = invite.appointment_type_ids[0]
                invite.suggested_staff_user_ids = app_type.staff_user_ids
                invite.suggested_staff_user_count = len(app_type.staff_user_ids)
                invite.suggested_resource_ids = app_type.resource_ids
                invite.suggested_resource_count = len(app_type.resource_ids)
            else:
                invite.suggested_staff_user_ids = False
                invite.suggested_staff_user_count = 0
                invite.suggested_resource_ids = False
                invite.suggested_resource_count = 0

    @api.depends("calendar_event_ids")
    def _compute_booked_event_count(self):
        for inv in self:
            inv.calendar_event_count = len(inv.calendar_event_ids)

    @api.onchange("resources_choice", "appointment_type_ids")
    def _onchange_resources_choice(self):
        if self.schedule_based_on != "users":
            return
        if self.resources_choice == "current_user":
            self.staff_user_ids = self.env.user
        elif self.resources_choice == "all_assigned_resources":
            self.staff_user_ids = False
        self._refresh_short_code_on_scope_change()

    @api.onchange("resources_resource_choice", "appointment_type_ids")
    def _onchange_resources_resource_choice(self):
        if self.schedule_based_on != "resources":
            return
        if self.resources_resource_choice == "all_assigned_resources":
            self.resource_ids = False
        self._refresh_short_code_on_scope_change()

    def _refresh_short_code_on_scope_change(self):
        existing = self._find_identical_config(
            self.appointment_type_ids.ids,
            self.staff_user_ids.ids,
            self.resource_ids.ids,
        )
        if existing:
            self.short_code = existing.short_code
        elif self.short_code and self.sudo().search_count([("short_code", "=", self.short_code)]):
            self.short_code = self._get_unique_short_code(
                short_code=self.short_code,
                appointment_type=(
                    self.appointment_type_ids[:1]
                    if len(self.appointment_type_ids) == 1
                    else None
                ),
            )

    @api.constrains("short_code")
    def _check_short_code_format(self):
        for invite in self:
            if not invite.short_code or not SHORT_CODE_RE.match(invite.short_code):
                raise ValidationError(
                    _("Short codes may only contain letters, digits, hyphens, and underscores.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        reused = self.browse()
        to_create = []
        for vals in vals_list:
            app_ids = self._extract_ids_from_cmd(vals.get("appointment_type_ids"))
            staff_ids = self._extract_ids_from_cmd(vals.get("staff_user_ids"))
            res_ids = self._extract_ids_from_cmd(vals.get("resource_ids"))
            code = vals.get("short_code")
            existing = self._find_identical_config(app_ids, staff_ids, res_ids)
            if existing and (not code or code == existing.short_code):
                reused |= existing
            else:
                if not code:
                    app_type = (
                        self.env["appointment.type"]
                        .with_context(active_test=False)
                        .browse(app_ids[:1])
                        if len(app_ids) == 1
                        else None
                    )
                    token = vals.get("access_token") or uuid.uuid4().hex
                    vals.setdefault("access_token", token)
                    draft = self.new({"access_token": token})
                    vals["short_code"] = draft._get_unique_short_code(
                        short_code=code,
                        appointment_type=app_type or None,
                    )
                to_create.append(vals)
        created = super().create(to_create) if to_create else self.browse()
        return reused | created

    def _get_invitation_url_parameters(self):
        self.ensure_one()
        params = {}
        if len(self.appointment_type_ids) > 1:
            params["filter_appointment_type_ids"] = str(sorted(self.appointment_type_ids.ids))
        if self.staff_user_ids:
            params["filter_staff_user_ids"] = str(sorted(self.staff_user_ids.ids))
        if self.resource_ids:
            params["filter_resource_ids"] = str(sorted(self.resource_ids.ids))
        return params

    def _get_redirect_url_parameters(self):
        self.ensure_one()
        params = self._get_invitation_url_parameters()
        params["invite_token"] = self.access_token
        return params

    def _check_appointments_params(
        self,
        appointment_types,
        users=None,
        resources=None,
    ):
        """Return True iff the requested filters match this invitation link's scope."""
        self.ensure_one()
        allowed_types = self.appointment_type_ids
        if allowed_types and any(at not in allowed_types for at in appointment_types):
            return False
        if self.staff_user_ids:
            req_users = set(users.ids) if users else set()
            if req_users and not req_users.issubset(set(self.staff_user_ids.ids)):
                return False
        if self.resource_ids:
            req_res = set(resources.ids) if resources else set()
            if req_res and not req_res.issubset(set(self.resource_ids.ids)):
                return False
        return True

    def action_open_calendar_events(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Bookings"),
            "res_model": "calendar.event",
            "view_mode": "list,calendar,form",
            "views": [[False, "list"], [False, "calendar"], [False, "form"]],
            "domain": [("appointment_invite_id", "=", self.id)],
        }

    @api.autovacuum
    def _gc_appointment_invite(self):
        cutoff = fields.Datetime.now() - timedelta(days=180)
        old_invites = self.search([("create_date", "<", cutoff)])
        to_remove = old_invites.filtered(
            lambda inv: (
                not inv.calendar_event_ids or max(inv.calendar_event_ids.mapped("stop")) < cutoff
            )
        )
        if to_remove:
            to_remove.unlink()
