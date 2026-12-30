# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

TRAVEL_ESTIMATE_KEYS = (
    "travel_time_in",
    "travel_distance_in",
    "travel_time_out",
    "travel_distance_out",
)
TRAVEL_STALE_TRIGGERS = ("start_datetime", "end_datetime", "resource_ids", "partner_id")
DAY_HOURS = 3600.0


class FieldServicePlanningSlot(models.Model):
    _name = "planning.slot"
    _inherit = ["planning.slot", "portal.mixin", "rating.mixin", "mail.activity.mixin"]
    _order = "start_datetime desc, priority desc, id desc"

    @api.model_create_multi
    def create(self, vals_list):
        slots = super().create(vals_list)
        slots.filtered(lambda s: s._field_service_is_time_allocated())._eval_alloc_pct()
        return slots

    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Customer",
        store=True,
        readonly=False,
        index="btree_not_null",
        check_company=True,
        group_expand="_group_expand_partner_id",
        tracking=True,
    )
    partner_phone = fields.Char(
        string="Phone",
        compute="_compute_partner_phone",
        inverse="_inverse_partner_phone",
        store=True,
        copy=False,
        tracking=True,
    )
    partner_name = fields.Char(string="Customer Name", related="partner_id.name", readonly=True)
    partner_city = fields.Char(string="City", related="partner_id.city", readonly=True)
    partner_zip = fields.Char(string="ZIP", related="partner_id.zip", readonly=True)
    partner_street = fields.Char(string="Street", related="partner_id.street", readonly=True)
    partner_street2 = fields.Char(string="Street2", related="partner_id.street2", readonly=True)
    partner_country_id = fields.Many2one(  # related country
        "res.country",
        string="Country",
        related="partner_id.country_id",
        readonly=True,
    )
    partner_state_id = fields.Many2one(
        comodel_name="res.country.state",
        string="State",
        related="partner_id.state_id",
        readonly=True,
    )
    partner_address = fields.Char(string="Address", compute="_compute_partner_address")
    sequence = fields.Integer(string="Sequence", default=10)
    worksheet_signature = fields.Binary(string="Signature", attachment=True, copy=False, store=True)
    worksheet_signed_by = fields.Char(string="Signed By", copy=False)
    break_time = fields.Float(
        string="Break Time",
        compute="_compute_break_time",
        inverse="_inverse_break_time",
        store=True,
        readonly=False,
        tracking=True,
    )
    show_customer_preview = fields.Boolean(
        string="Show Customer Preview", compute="_compute_show_report_buttons"
    )
    show_sign_report = fields.Boolean(
        string="Show Sign Report", compute="_compute_show_report_buttons"
    )
    rating_last_label = fields.Char(
        string="Rating Label", compute="_compute_rating_last_label", compute_sudo=True
    )
    break_time_label = fields.Char(
        string="Break Duration", compute="_compute_break_time_label"
    )
    priority = fields.Selection(
        [
            ("0", "Low"),
            ("1", "Medium"),
            ("2", "High"),
            ("3", "Urgent"),
        ],
        string="Priority",
        default="0",
        tracking=True,
    )
    travel_time_in = fields.Float(string="Travel Time In (h)", digits=(16, 4), copy=False)
    travel_distance_in = fields.Float(string="Travel Distance In (km)", digits=(16, 2), copy=False)
    travel_time_out = fields.Float(string="Travel Time Out (h)", digits=(16, 4), copy=False)
    travel_distance_out = fields.Float(
        string="Travel Distance Out (km)", digits=(16, 2), copy=False
    )
    travel_times_up_to_date = fields.Boolean(
        string="Travel Times Up To Date",
        compute="_compute_travel_times_up_to_date",
        inverse="_inverse_travel_times_up_to_date",
        store=True,
    )

    state = fields.Selection(
        selection_add=[
            ("3_in_progress", "In Progress"),
            ("4_completed", "Completed"),
        ],
        ondelete={"3_in_progress": "set default", "4_completed": "set default"},
        tracking=True,
    )
    allocated_hours = fields.Float(
        string="Allocated Time",
        compute="_eval_alloc_hours",
        store=True,
        readonly=False,
        tracking=True,
    )
    end_datetime = fields.Datetime(
        string="End Date",
        compute="_eval_dates_from_template",
        store=True,
        readonly=False,
        copy=True,
        tracking=True,
    )

    @api.model
    def _group_expand_partner_id(self, partners, domain):  # partner group expand
        slots = self.sudo().search([("partner_id", "!=", False)])
        slot_partners = slots.mapped("partner_id")
        return partners | slot_partners

    def _compute_display_name(self):
        super()._compute_display_name()
        for slot in self:
            if slot.partner_id:
                label = f"{slot.partner_id.name} - {slot.display_name}"
                slot.display_name = label

    @api.depends("partner_id")
    def _compute_partner_phone(self):
        for slot in self:
            slot.partner_phone = slot.partner_id.phone or False  # copy phone

    def _inverse_partner_phone(self):
        for slot in self:
            if slot.partner_id and slot.partner_phone:
                slot.partner_id.sudo().write({"phone": slot.partner_phone})

    @api.depends(
        "partner_id",
        "partner_id.street",
        "partner_id.street2",
        "partner_id.zip",
        "partner_id.city",
        "partner_id.country_id",
    )
    def _compute_partner_address(self):  # formatted address
        for slot in self:
            partner = slot.partner_id
            if not partner:
                slot.partner_address = False
                continue
            parts = [partner.street, partner.street2, partner.zip, partner.city]
            if partner.country_id:
                parts.append(partner.country_id.name)
            slot.partner_address = ", ".join(part for part in parts if part) or partner.name

    def _field_service_resource_factor(self):
        self.ensure_one()
        public_employees = self.sudo().employee_public_ids
        if public_employees:
            return len(public_employees)
        human_resources = self.resource_ids.filtered(lambda r: r.resource_type == "user")
        if human_resources:
            return len(human_resources)
        return max(len(self.resource_ids), 1)

    def _field_service_span_hours(self):
        self.ensure_one()
        if not (self.start_datetime and self.end_datetime):  # missing bounds
            return 0.0
        return max((self.end_datetime - self.start_datetime).total_seconds() / DAY_HOURS, 0.0)

    @api.depends("start_datetime", "end_datetime", "allocated_hours", "resource_ids")
    def _compute_break_time(self):  # break duration
        if self.env.context.get("planning_keep_break_time"):
            return
        for slot in self:
            if not (slot.start_datetime and slot.end_datetime):  # no span yet
                slot.break_time = slot.break_time or 0.0
                continue
            span = slot._field_service_span_hours() * slot._field_service_resource_factor()
            slot.break_time = max(0.0, round(span - (slot.allocated_hours or 0.0), 4))

    def _field_service_is_time_allocated(self):
        self.ensure_one()
        return bool(
            self.start_datetime
            and self.end_datetime
            and self.allocation_type == "planning"
        )

    def _get_in_schedule_break_time(self):
        """Break time that falls inside the shift's scheduled working hours."""
        self.ensure_one()
        if not (self.start_datetime and self.end_datetime):
            return 0.0
        span = self._field_service_span_hours() * self._field_service_resource_factor()
        working_hours = self._get_working_hours_for_slot()
        return max(0.0, round((self.break_time or 0.0) - (span - working_hours), 4))

    @api.depends("allocated_hours", "break_time", "start_datetime", "end_datetime", "resource_ids")
    def _eval_alloc_pct(self):
        super()._eval_alloc_pct()
        for slot in self:
            if not slot._field_service_is_time_allocated():
                continue
            allocated = slot.allocated_hours or 0.0
            in_schedule_break = slot._get_in_schedule_break_time()
            denominator = allocated + in_schedule_break
            slot.allocated_percentage = (
                round(100.0 * allocated / denominator, 2) if denominator else 0.0
            )

    @api.onchange("break_time")
    def _onchange_break_time(self):
        if not (self.start_datetime and self.end_datetime):
            return
        span = self._field_service_span_hours() * self._field_service_resource_factor()
        allocated_hours = max(0.0, round(span - max(self.break_time or 0.0, 0.0), 4))
        self.allocated_hours = allocated_hours
        if self._field_service_is_time_allocated():
            in_schedule_break = self._get_in_schedule_break_time()
            denominator = allocated_hours + in_schedule_break
            self.allocated_percentage = (
                round(100.0 * allocated_hours / denominator, 2) if denominator else 0.0
            )

    def _inverse_break_time(self):
        for slot in self:
            if not (slot.start_datetime and slot.end_datetime):  # no span yet
                continue
            span = slot._field_service_span_hours() * slot._field_service_resource_factor()
            slot.with_context(planning_keep_allocated_hours=True).write(
                {"allocated_hours": max(0.0, round(span - (slot.break_time or 0.0), 4))}
            )

    @api.depends("travel_time_in", "travel_distance_in", "travel_time_out", "travel_distance_out")
    def _compute_travel_times_up_to_date(self):  # freshness flag
        for slot in self:
            slot.travel_times_up_to_date = any(
                getattr(slot, key) for key in TRAVEL_ESTIMATE_KEYS
            ) or not (slot.travel_time_in or slot.travel_distance_in)

    def _inverse_travel_times_up_to_date(self):  # no-op inverse
        return True

    def write(self, vals):
        is_manager = self.env.user.has_group("planning.group_planning_manager")
        if vals.get("state") == "1_draft":
            if not is_manager:
                raise UserError(
                    _("Only planning managers can move an intervention back to draft.")
                )
            if self.filtered(lambda s: s.state in ("3_in_progress", "4_completed")):
                raise UserError(
                    _("An intervention in progress or completed cannot be moved back to draft.")
                )
        if "start_datetime" in vals and not vals.get("start_datetime"):
            if self.filtered(lambda s: s.state in ("3_in_progress", "4_completed")):
                raise UserError(
                    _("An intervention in progress or completed cannot be unscheduled.")
                )
        if "resource_ids" in vals and not self.env.user.has_group(
            "planning.group_planning_manager"
        ):
            for slot in self:
                new_ids = slot._field_service_apply_resource_commands(vals["resource_ids"])
                if new_ids is not None and slot._field_service_is_self_unassigning(new_ids):
                    error = slot._field_service_self_unassign_error()
                    if error:
                        raise UserError(error)
        stale = [
            key
            for key in TRAVEL_STALE_TRIGGERS
            if key in vals and not self.env.context.get("planning_keep_travel_times")
        ]
        res = super().write(vals)
        if stale and not self.env.context.get("planning_keep_travel_times"):
            self.sudo().with_context(planning_keep_travel_times=True).write(
                {"travel_times_up_to_date": False}
            )
        return res

    def _field_service_apply_resource_commands(self, command_list):
        """Return the resource ids a command list leaves on this slot."""
        self.ensure_one()
        if not isinstance(command_list, (list, tuple)):
            return None
        source = self._origin if self._origin else self
        current = set(source.sudo().resource_ids.ids)
        new_ids = set(current)
        for command in command_list:
            if not isinstance(command, (list, tuple)) or not command:
                continue
            code = command[0]
            if code == 6:
                new_ids = set(command[2] or [])
            elif code == 5:
                new_ids = set()
            elif code == 4 and len(command) > 1:
                new_ids.add(command[1])
            elif code == 3 and len(command) > 1:
                new_ids.discard(command[1])
            elif code == 2 and len(command) > 1:
                new_ids.discard(command[1])
        return new_ids

    # ------------------------------------------------------------------
    # Intervention lifecycle
    # ------------------------------------------------------------------
    def _field_service_now(self):
        return fields.Datetime.now()

    def _can_user_manage_intervention(self):
        self.ensure_one()
        user = self.env.user
        if user.has_group("planning.group_planning_manager"):
            return True
        return bool(set(self.sudo().user_ids.ids) & {user.id})

    @api.depends_context("uid")
    def _eval_manager_editable(self):
        super()._eval_manager_editable()
        user = self.env.user
        is_planning_user = user.has_group("planning.group_planning_user")
        for slot in self:
            if slot.can_edit:
                continue
            source = slot._origin if slot._origin else slot
            assigned_users = set(source.sudo().user_ids.ids) if source else set()
            slot.can_edit = bool(
                is_planning_user
                and slot.state != "1_draft"
                and user.id in assigned_users
            )

    def _field_service_self_unassign_error(self):
        """Return the first policy reason blocking the current user's removal."""
        self.ensure_one()
        if not self.sudo().allow_self_unassign:
            return _("Self-unassignment is disabled by company policy.")
        if self.sudo().is_past:
            return _("You cannot remove yourself from a past shift.")
        if self.sudo().is_unassign_deadline_passed:
            return _("The deadline to remove yourself from this shift has passed.")
        return False

    def _field_service_self_unassign_allowed(self):
        self.ensure_one()
        user = self.env.user
        if user.has_group("planning.group_planning_manager"):
            return True
        return not self._field_service_self_unassign_error()

    def _field_service_is_self_unassigning(self, new_resource_ids):
        self.ensure_one()
        user = self.env.user
        if user.has_group("planning.group_planning_manager"):
            return False
        source = self._origin if self._origin else self
        resource = (
            user._field_service_resource()
            if hasattr(user, "_field_service_resource")
            else user.resource_ids[:1]
        )
        if not resource:
            return False
        if resource.id not in set(source.resource_ids.ids):
            return False
        return resource.id not in set(new_resource_ids)

    @api.onchange("resource_ids")
    def _onchange_resource_ids(self):
        if self._origin and self._field_service_is_self_unassigning(self.resource_ids.ids):
            error = self._origin._field_service_self_unassign_error()
            if error:
                return {"warning": {"title": _("Self-unassignment"), "message": error}}
        return None

    def action_sign_in(self):
        now = self._field_service_now()
        for slot in self:
            if slot.state != "2_published":
                raise UserError(_("Only scheduled interventions can be started."))
            vals = {"state": "3_in_progress", "start_datetime": now}
            if not slot.resource_ids:
                resource = self.env.user._field_service_resource()
                if resource:
                    vals["resource_ids"] = [(6, 0, resource.ids)]
            allocated = max(slot.allocated_hours or 0.0, 0.0)
            if not slot.end_datetime or slot.end_datetime <= now:
                public_employees = slot.sudo().employee_public_ids
                per_employee = allocated / len(public_employees) if public_employees else allocated
                hours = per_employee + (slot.break_time or 0.0)
                if not hours:
                    hours = 1.0
                vals["end_datetime"] = now + timedelta(hours=hours)
                vals["allocated_hours"] = max(allocated, 1.0)
            slot.sudo().with_context(
                planning_keep_allocated_hours=True,
                planning_keep_break_time=True,
                planning_keep_travel_times=True,
            ).write(vals)
            slot._send_geolocation(message="start")
        return True

    def action_complete(self, from_status_bar=False):  # complete intervention
        res = self._action_complete(from_status_bar=from_status_bar)
        if from_status_bar:
            customer_slots = self.filtered(lambda slot: slot.partner_id)
            if customer_slots:
                return customer_slots[:1].action_send_report()
            return res
        for slot in self:
            if not slot._can_sign_report():
                slot._send_intervention_rating_mail()
        return res

    def action_send(self):
        completed = self.filtered(lambda s: s.state == "4_completed")
        if completed and completed == self:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "message": _("This intervention is already completed."),
                    "sticky": False,
                },
            }
        pending = self - completed
        draft_with_customer = pending.filtered(
            lambda s: s.state == "1_draft" and s.partner_id
        )
        res = super(FieldServicePlanningSlot, pending).action_send()
        if not self.env.context.get("field_service_skip_confirmation"):
            published = draft_with_customer.filtered(lambda s: s.state == "2_published")
            if published:
                published.sudo()._send_intervention_scheduled()
        return res

    def action_planning_publish_and_send(self):
        draft_with_customer = self.filtered(
            lambda s: s.state == "1_draft" and s.partner_id
        )
        res = super(
            FieldServicePlanningSlot,
            self.with_context(field_service_skip_confirmation=True),
        ).action_planning_publish_and_send()
        published = draft_with_customer.filtered(lambda s: s.state == "2_published")
        if published:
            published.sudo()._send_intervention_scheduled()
        return res

    def _action_complete(self, from_status_bar=False):  # completion core
        now = self._field_service_now()
        for slot in self:
            if slot.state not in ("3_in_progress", "2_published"):
                raise UserError(_("Only interventions in progress can be completed."))
            vals = {"state": "4_completed"}
            if not from_status_bar:
                start_dt = slot.start_datetime or now
                end_dt = max(now, start_dt + timedelta(seconds=1))
                vals["end_datetime"] = end_dt
                vals["allocated_hours"] = max(slot.allocated_hours or 0.0, 0.0)
            slot.sudo().with_context(
                planning_keep_allocated_hours=True,
                planning_keep_break_time=True,
                planning_keep_travel_times=True,
            ).write(vals)
            slot._send_geolocation(message="complete")
        return True

    def action_preview_worksheet(self):  # portal preview
        self.ensure_one()
        self._portal_ensure_token()
        return {
            "type": "ir.actions.act_url",
            "url": self.get_portal_url(),
            "target": "self",
        }

    def get_portal_url(self, suffix=None, report_type=None, download=None, query_string=None):
        self.ensure_one()
        url = f"/my/field-service/{self.id}"
        if suffix:
            url += "/" + suffix
        params = []
        token = self._portal_ensure_token()
        if token:
            params.append(f"access_token={token}")
        if report_type:
            params.append(f"report_type={report_type}")
        if download:
            params.append("download=true")
        if query_string:
            params.append(query_string)
        if params:
            url += "?" + "&".join(params)
        return url

    def _compute_access_url(self):
        for slot in self:
            slot.access_url = f"/my/field-service/{slot.id}"  # portal link

    def action_sign_report(self):
        self.ensure_one()
        return self.action_preview_worksheet()

    def action_send_report(self):
        self.ensure_one()
        template = self.env.ref(
            "planning_field_service.mail_template_send_report", raise_if_not_found=False
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Send Report"),
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model": "planning.slot",
                "default_res_ids": [self.id],
                "default_template_id": template.id if template else False,
                "default_composition_mode": "comment",
                "default_use_template": bool(template),
            },
        }

    def action_open_map_navigation(self):  # navigate action
        self.ensure_one()
        if self.partner_id:
            return self.partner_id.action_partner_navigate()
        return False

    def action_open_ratings(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("rating.rating_action")
        action["domain"] = [("res_model", "=", self._name), ("res_id", "=", self.id)]
        action["context"] = {"default_res_model": self._name, "default_res_id": self.id}
        return action

    # ------------------------------------------------------------------
    # Report availability (R5)
    # ------------------------------------------------------------------
    @api.model
    def _field_service_feature_enabled(self, xmlid):
        group = self.env.ref(xmlid, raise_if_not_found=False)
        if not group:
            return False
        group_sudo = group.sudo()
        user_group = self.env.ref("base.group_user", raise_if_not_found=False)
        if user_group and group_sudo in user_group.sudo().implied_ids:
            return True
        if group_sudo in self.env.user.sudo().group_ids:
            return True
        return bool(group_sudo.all_user_ids)

    def _field_service_report_condition(self):
        return self._field_service_feature_enabled(
            "planning.group_field_service_allow_customer_report"
        )

    def _is_intervention_report_available(self):  # report availability
        self.ensure_one()
        if not self._field_service_report_condition():
            return False
        domain = self._get_is_intervention_report_available_domain()
        if not domain:
            return True
        return bool(self.sudo().search_count([("id", "=", self.id)] + list(domain), limit=1))

    def _get_is_intervention_report_available_domain(self):  # availability domain
        if not self._field_service_feature_enabled(
            "planning.group_field_service_allow_customer_report"
        ):
            return [("id", "=", 0)]
        return []

    def _can_show_sign_report_button(self):  # sign button state
        self.ensure_one()
        return (
            self.state in ("3_in_progress", "4_completed")
            and self._is_intervention_report_available()
        )

    def _can_sign_report(self):
        self.ensure_one()
        return self._can_show_sign_report_button() and not self.worksheet_signed_by

    @api.depends_context("uid")
    @api.depends("state", "worksheet_signed_by")
    def _compute_show_report_buttons(self):
        for slot in self:
            available = slot._is_intervention_report_available()
            can_show = slot._can_show_sign_report_button()
            slot.show_customer_preview = available and slot.state == "4_completed"
            slot.show_sign_report = can_show and not slot.worksheet_signed_by

    @api.depends("rating_last_value", "rating_count")
    def _compute_rating_last_label(self):
        for slot in self:
            if not slot.rating_count:
                slot.rating_last_label = ""
            elif slot.rating_last_value >= 4.0:
                slot.rating_last_label = _("Happy")
            elif slot.rating_last_value >= 2.5:
                slot.rating_last_label = _("Okay")
            else:
                slot.rating_last_label = _("Dissatisfied")

    @api.depends("break_time")
    def _compute_break_time_label(self):
        for slot in self:
            minutes = int(round((slot.break_time or 0.0) * 60))
            if minutes <= 0:
                slot.break_time_label = ""
            else:
                hrs, mins = divmod(minutes, 60)
                slot.break_time_label = f"+ {hrs}h {mins:02d}m break" if mins else f"+ {hrs}h break"

    # ------------------------------------------------------------------
    # Emails & geolocation
    # ------------------------------------------------------------------
    def _field_service_confirmation_template(self):
        self.ensure_one()
        return self.sudo().company_id.field_service_confirmation_mail_template_id

    def _send_intervention_scheduled(self):  # scheduled confirmation mail
        slots_by_company = {}
        for slot in self:
            company = slot.company_id or self.env.company
            slots_by_company.setdefault(company, self.env["planning.slot"])
            if slot.partner_id and slot.partner_id.email:
                slots_by_company[company] |= slot
        for company, slots in slots_by_company.items():
            company = company.sudo()
            if not company.field_service_confirmation_email:
                continue
            template = company.field_service_confirmation_mail_template_id
            if not template or not slots:
                continue
            slots.sudo().message_post_with_source(
                template,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
                email_layout_xmlid="mail.mail_notification_layout",
            )
        return True

    def _rating_get_operator(self):
        self.ensure_one()
        public_employee = self.sudo().employee_public_ids[:1]
        if public_employee and public_employee.work_contact_id:
            return public_employee.work_contact_id
        return self.env["res.partner"]

    def _rating_get_partner(self):
        self.ensure_one()
        return self.sudo().partner_id

    def _send_intervention_rating_mail(self, force_send=False):  # rating request mail
        for slot in self:
            if not slot._field_service_feature_enabled(
                "planning.group_field_service_allow_customer_ratings"
            ):
                continue
            if not slot.partner_id or not slot.partner_id.email:
                continue
            template_id = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_int("planning_field_service.rating_shift_request_mail_template_id", 0)
            )
            template = (
                self.env["mail.template"].sudo().browse(template_id).exists()
                if template_id
                else False
            )
            if not template:
                continue
            slot.rating_send_request(
                template.sudo(), lang=slot.partner_id.lang or False, force_send=force_send
            )
        return True

    def _send_geolocation(self, message=""):
        for slot in self:
            if not slot._field_service_feature_enabled(
                "planning.group_field_service_allow_geolocation"
            ):
                continue
            resource = self.env.user._field_service_resource()
            if not resource:
                continue
            partner = resource._get_work_location(company=slot.company_id)
            partner._ensure_geolocalized()  # geolocalize work address
            if not partner._has_valid_coordinates():
                continue
            note = _("Location capture (%(action)s): latitude %(lat).5f, longitude %(lng).5f") % {
                "action": message or _("update"),
                "lat": partner.partner_latitude,
                "lng": partner.partner_longitude,
            }
            if partner.partner_latitude and partner.partner_longitude:
                map_url = (
                    f"https://www.openstreetmap.org/?mlat={partner.partner_latitude}"
                    f"&mlon={partner.partner_longitude}"
                    f"#map=16/{partner.partner_latitude}/{partner.partner_longitude}"
                )
                note = (
                    f'{note} <a href="{map_url}" target="_blank" rel="noopener">'
                    f'{_("View on map")}</a>'
                )
            slot.sudo().message_post(body=note, subtype_xmlid="mail.mt_note")
        return True

    # ------------------------------------------------------------------
    # Travel estimation (offline Haversine, R2/R3)
    # ------------------------------------------------------------------
    @api.model
    def _estimate_travel_times_without_mapbox(self, locations):  # local haversine
        """Offline Haversine estimator for an ordered list of partners."""
        partners = [
            loc
            for loc in (locations or [])
            if loc and hasattr(loc, "_get_travel_information_between_partners")
        ]
        results = []
        for origin, destination in zip(partners, partners[1:], strict=False):
            if origin == destination:
                results.append({"time": 0.0, "distance": 0.0})
                continue
            info = origin._get_travel_information_between_partners(destination)
            results.append(
                {"time": info["time"], "distance": info["distance"]}
                if info
                else {"time": 0.0, "distance": 0.0}
            )
        return results

    def update_slot_travel_times(self, slots=None, reschedule=False):
        if slots is None:
            slots = self
        if not isinstance(slots, models.BaseModel):
            slots = self.browse([getattr(s, "id", s) for s in slots])
        elif not slots and self:
            slots = self
        slots = slots.exists().sorted(
            key=lambda s: (s.start_datetime or fields.Datetime.now(), s.id)
        )
        by_resource = {}
        for slot in slots:
            if slot.state not in ("1_draft", "2_published", "3_in_progress"):
                continue
            resources = slot.resource_ids.filtered(lambda r: r.resource_type == "user")
            key = resources[:1].id or 0
            by_resource.setdefault(key, []).append(slot)
        for resource_id, day_slots in by_resource.items():
            resource = self.env["resource.resource"].browse(resource_id) if resource_id else None
            previous_partner = (
                resource._get_work_location(company=day_slots[0].company_id) if resource else False
            )
            for slot in day_slots:
                current = slot.partner_id
                if previous_partner and current:
                    info = previous_partner._get_travel_information_between_partners(current)
                    if info:
                        slot.with_context(planning_keep_travel_times=True).write(
                            {
                                "travel_time_in": info["time"],
                                "travel_distance_in": info["distance"],
                                "travel_time_out": info["time"],
                                "travel_distance_out": info["distance"],
                                "travel_times_up_to_date": True,
                            }
                        )
                previous_partner = current or previous_partner
        if reschedule:
            slots._reschedule_with_travel_times()
        return True

    @api.model
    def get_day_travel_estimates(self, slot_ids):
        """Pure-read Haversine travel-time estimates (in hours) for Day Gantt bars."""
        slots = self.sudo().browse([int(sid) for sid in (slot_ids or []) if sid]).exists()
        slots = slots.sorted(key=lambda s: (s.start_datetime or fields.Datetime.now(), s.id))
        estimates = {}
        by_res_day = {}
        for slot in slots:
            if slot.travel_time_in and slot.travel_time_in > 0:
                estimates[str(slot.id)] = round(float(slot.travel_time_in), 4)
                continue
            if not slot.partner_id:
                continue
            resources = slot.resource_ids.filtered(lambda r: r.resource_type == "user")
            res_id = resources[:1].id or 0
            day_key = slot.start_datetime.date().isoformat() if slot.start_datetime else ""
            by_res_day.setdefault((res_id, day_key), []).append(slot)
        for (res_id, _day), day_slots in by_res_day.items():
            resource = self.env["resource.resource"].sudo().browse(res_id) if res_id else None
            prev_partner = (
                resource._get_work_location(company=day_slots[0].company_id)
                if resource
                else day_slots[0].company_id.partner_id
            )
            for slot in day_slots:
                cur = slot.partner_id
                if prev_partner and cur:
                    info = prev_partner._get_travel_information_between_partners(cur)
                    if info and info.get("time"):
                        estimates[str(slot.id)] = round(float(info["time"]), 4)
                prev_partner = cur or prev_partner
        return estimates

    def _reschedule_with_travel_times(self):  # travel-aware shift reschedule
        draft_slots = self.filtered(lambda s: s.state == "1_draft" and s.partner_id)
        draft_slots = draft_slots.sorted(
            key=lambda s: (s.start_datetime or fields.Datetime.now(), s.id)
        )
        by_resource = {}
        for slot in draft_slots:
            resources = slot.resource_ids.filtered(lambda r: r.resource_type == "user")
            by_resource.setdefault(resources[:1].id or 0, []).append(slot)
        for resource_id, day_slots in by_resource.items():
            resource = self.env["resource.resource"].browse(resource_id) if resource_id else None
            cursor_dt = fields.Datetime.now()
            if resource:
                cursor_dt = max(cursor_dt, day_slots[0].start_datetime or cursor_dt)
            previous_partner = (
                resource._get_work_location(company=day_slots[0].company_id) if resource else False
            )
            for slot in day_slots:
                span_hours = max(slot._field_service_span_hours(), 0.0)
                if not span_hours:
                    span_hours = (slot.allocated_hours or 0.0) + (slot.break_time or 0.0) or 1.0
                travel_in = 0.0
                if previous_partner and slot.partner_id:
                    info = previous_partner._get_travel_information_between_partners(
                        slot.partner_id
                    )
                    if info:
                        travel_in = info["time"]
                new_start = cursor_dt + timedelta(hours=travel_in)
                new_end = new_start + timedelta(hours=span_hours)
                keep_ctx = {
                    "planning_keep_allocated_hours": True,
                    "planning_keep_break_time": True,
                    "planning_keep_travel_times": True,
                }
                slot.with_context(**keep_ctx).write(
                    {"start_datetime": new_start, "end_datetime": new_end}
                )
                # Flush the stored allocation fields while the keep context is active:
                # otherwise they are recomputed lazily on the next read without the
                # context and the allocated hours can change when the new interval
                # crosses a working-hours boundary (issue #3 CI flake).
                slot.with_context(**keep_ctx).flush_recordset(
                    ["allocated_hours", "allocated_percentage", "break_time"]
                )
                cursor_dt = new_end
                previous_partner = slot.partner_id
        return True

    # ------------------------------------------------------------------
    # Travel-aware Auto Plan hooks
    # ------------------------------------------------------------------
    def _prepare_auto_plan_data(self):
        slots = self.filtered(lambda s: not s.resource_ids and s.start_datetime and s.end_datetime)
        return {
            "slots": slots,
            "resources": self.env["resource.resource"]
            .sudo()
            .search(
                [
                    ("active", "=", True),
                    ("resource_type", "=", "user"),
                    ("company_id", "in", self.env.companies.ids + [False]),
                ]
            ),
        }

    def _auto_plan_get_neighbouring_shifts(self, resource, slot):
        return self.sudo().search(
            [
                ("resource_ids", "in", resource.ids),
                ("start_datetime", "!=", False),
                ("end_datetime", "!=", False),
                ("id", "!=", slot.id),
                ("start_datetime", ">=", slot.start_datetime - timedelta(hours=12)),
                ("start_datetime", "<=", slot.start_datetime + timedelta(hours=12)),
            ],
            order="start_datetime asc",
        )

    def _auto_plan_get_gap_placement(self, resource, slot):
        neighbours = self._auto_plan_get_neighbouring_shifts(resource, slot)
        score = 0.0
        if slot.partner_id:
            for neighbour in neighbours[:2]:
                if neighbour.partner_id:
                    info = neighbour.partner_id._get_travel_information_between_partners(
                        slot.partner_id
                    )
                    if info:
                        score += info["distance"]
            work = resource._get_work_location(company=slot.company_id)
            if work and slot.partner_id:
                info = work._get_travel_information_between_partners(slot.partner_id)
                if info:
                    score += info["distance"] * 0.25
        return score

    def _auto_plan_assign_resource(self, slot, candidates):
        best, best_score = None, None
        for candidate in candidates:
            if not self._filter_available_resource_ids(
                candidate,
                slot.start_datetime,
                slot.end_datetime,
                slot.allocated_percentage or 100.0,
                exclude_slot_id=slot.id,
            ):
                continue
            score = self._auto_plan_get_gap_placement(candidate, slot)
            if best_score is None or score < best_score:
                best, best_score = candidate, score
        return best

    def _auto_plan_estimate_travel_times(self, slots):
        return self.update_slot_travel_times(slots, reschedule=False)

    def _auto_plan_slots(self):
        rollback_map = super()._auto_plan_slots()
        if rollback_map:
            assigned = self.browse([int(k) for k in rollback_map])
            self.sudo().update_slot_travel_times(assigned, reschedule=False)
        return rollback_map

    @api.model
    def action_rollback_auto_plan_ids(self, rollback_map):
        res_ids = [int(k) for k in (rollback_map or {})]
        res = super().action_rollback_auto_plan_ids(rollback_map)
        if res_ids:
            self.browse(res_ids).sudo().write({key: False for key in TRAVEL_ESTIMATE_KEYS})
        return res

    # ------------------------------------------------------------------
    # Gantt data hook: resource work locations on day scale
    # ------------------------------------------------------------------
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
        kwargs = {
            "domain": domain,
            "groupby": groupby,
            "read_specification": read_specification,
            "limit": limit,
            "offset": offset,
            "unavailability_fields": unavailability_fields,
            "progress_bar_fields": progress_bar_fields,
            "start_date": start_date,
            "stop_date": stop_date,
            "scale": scale,
        }
        res = super().get_gantt_data(**kwargs)
        if scale == "day" and self.env.user.has_group("planning.group_planning_manager"):
            locations = {}
            resources = (
                self.env["resource.resource"]
                .sudo()
                .search([("id", "in", [int(k) for k in (res.get("resources_info") or {})])])
            )
            for resource in resources:
                partner = resource._get_work_location()
                if partner and partner._has_valid_coordinates():
                    locations[str(resource.id)] = {
                        "partner_id": partner.id,
                        "name": partner.display_name,
                        "latitude": partner.partner_latitude,
                        "longitude": partner.partner_longitude,
                    }
            res["resource_work_locations"] = locations
        return res
