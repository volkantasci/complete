# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import calendar
import logging
from datetime import datetime, time, timedelta
from uuid import uuid4

from odoo import api, fields, models, modules
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import SQL

from .domain_guard import (
    CAMPAIGN_COORD_KEYS,
    DATE_ALLOWED_TYPES,
    DEDUP_ALLOWED_TYPES,
    INTERVAL_UNIT_SELECTION,
    MAIL_INTERACTION_TRIGGERS,
    NEGATIVE_TO_POSITIVE_TRIGGER,
    assert_domain_not_restricted,
    assert_valid_coordinates,
    combine_or_domains,
    parse_domain_expr,
    plan_schedule_datetime,
)

_logger = logging.getLogger(__name__)

_ENROLL_ACTION_TARGET_MODELS: frozenset[str] = frozenset({"res.partner"})
_X_STEP = 350
_Y_ROW = 150


class MarketingCampaign(models.Model):
    _name = "marketing.campaign"
    _description = "Marketing Campaign"
    _inherits = {"utm.campaign": "utm_campaign_id"}
    _inherit = ["mail.activity.mixin", "mail.thread"]
    _order = "create_date desc"

    utm_campaign_id = fields.Many2one(
        comodel_name="utm.campaign",
        string="UTM Campaign",
        required=True,
        ondelete="restrict",
        index=True,
    )
    responsible_partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Responsible Partner",
        related="utm_campaign_id.user_id.partner_id",
        readonly=True,
    )
    campaign_title = fields.Char(
        string="Campaign Title",
        related="utm_campaign_id.title",
        readonly=False,
        tracking=1,
    )
    active = fields.Boolean(default=True)
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("running", "Running"),
            ("stopped", "Stopped"),
        ],
        string="State",
        default="draft",
        required=True,
        copy=False,
        tracking=2,
        group_expand=True,
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target",
        required=True,
        ondelete="cascade",
        index=True,
        tracking=True,
        default=lambda self: self.env.ref("base.model_res_partner", raise_if_not_found=False),
        domain="[('is_mail_thread', '=', True), ('model', '!=', 'mail.blacklist')]",
    )
    model_name = fields.Char(
        string="Model Name",
        related="model_id.model",
        store=True,
        readonly=True,
    )
    enroll_unique_field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Deduplication via",
        compute="_compute_enroll_unique_field_id",
        store=True,
        readonly=False,
        domain=(
            "[('model_id', '=', model_id), ('store', '=', True), "
            "('ttype', 'in', ('char', 'integer', 'many2one', 'text', 'selection'))]"
        ),
        help="Prevent enrolling multiple records that share the same value on this field.",
    )
    enroll_multiple = fields.Boolean(
        string="Participants can re-enroll",
        default=False,
        help="Allow records to enter this campaign more than once over time.",
    )
    enroll_type = fields.Selection(
        selection=[
            ("domain", "Filter"),
            ("action", "Event"),
            ("date", "Date"),
            ("anniversary", "Anniversary"),
            ("on_demand", "Manual"),
            ("webhook", "Webhook"),
        ],
        string="Trigger type",
        required=True,
        default="domain",
    )
    blacklisted_enroll_type = fields.Json(compute="_compute_blacklisted_enroll_type")
    enroll_domain = fields.Char(
        string="Filter",
        compute="_compute_enroll_domain",
        store=True,
        readonly=False,
        tracking=True,
        default="[]",
    )
    enroll_recipients_count = fields.Integer(compute="_compute_enroll_recipients_count")
    enroll_date_field_id = fields.Many2one(
        comodel_name="ir.model.fields",
        string="Date Field",
        compute="_compute_enroll_date_fields",
        store=True,
        readonly=False,
        domain=(
            "[('model_id', '=', model_id), ('store', '=', True), "
            "('ttype', 'in', ('date', 'datetime'))]"
        ),
    )
    enroll_date_delay_number = fields.Integer(
        string="Delay",
        compute="_compute_enroll_date_fields",
        store=True,
        readonly=False,
    )
    enroll_date_delay_type = fields.Selection(
        selection=INTERVAL_UNIT_SELECTION,
        string="Delay Unit",
        compute="_compute_enroll_date_fields",
        store=True,
        readonly=False,
    )
    enroll_date_delay_order = fields.Selection(
        selection=[("after", "After"), ("before", "Before")],
        string="Delay Order",
        compute="_compute_enroll_date_fields",
        store=True,
        readonly=False,
    )
    enroll_action_type = fields.Selection(
        selection=[("subscribe", "Subscribed to List")],
        string="Event Type",
        compute="_compute_enroll_action_type",
        store=True,
        readonly=False,
    )
    mailing_list_ids = fields.Many2many(
        comodel_name="mailing.list",
        relation="marketing_campaign_mailing_list_rel",
        column1="campaign_id",
        column2="mailing_list_id",
        string="Mailing Lists",
        compute="_compute_mailing_list_ids",
        store=True,
        readonly=False,
    )
    webhook_url = fields.Char(
        string="Webhook URL",
        compute="_compute_webhook_url",
        help="Send HTTP POST JSON payloads to enroll matching records.",
    )
    webhook_uuid = fields.Char(
        string="Webhook Secret",
        default=lambda self: str(uuid4()),
        readonly=True,
        copy=False,
    )
    webhook_allow_create = fields.Boolean(
        string="Allow Create",
        default=False,
        help="Create records from create_values when search_domain matches nothing.",
    )
    webhook_log_calls = fields.Boolean(
        string="Log Calls",
        default=False,
        copy=False,
        groups="base.group_system",
    )
    mailing_filter_ids = fields.Many2many(
        comodel_name="mailing.filter",
        relation="marketing_campaign_filter_rel",
        column1="campaign_id",
        column2="filter_id",
        string="Dynamic Lists",
        compute="_compute_mailing_filter_ids",
        store=True,
        readonly=False,
        domain="[('mailing_model_name', '=', model_name)]",
    )
    cron_enroll_failure_dt = fields.Datetime(string="Enroll Failure")
    cron_activities_failure_dt = fields.Datetime(string="Execution Failure")
    marketing_activity_ids = fields.One2many(
        comodel_name="marketing.activity",
        inverse_name="campaign_id",
        string="Workflow Activities",
        copy=False,
    )
    mass_mailing_count = fields.Integer(
        string="Mailings",
        compute="_compute_mass_mailing_count",
    )
    link_tracker_click_count = fields.Integer(
        string="Clicks",
        compute="_compute_link_tracker_click_count",
    )
    last_sync_date = fields.Datetime(string="Last Sync", copy=False)
    require_sync = fields.Boolean(compute="_compute_require_sync")
    scheduling_calendar_id = fields.Many2one(
        comodel_name="resource.calendar",
        string="Use Calendar",
        ondelete="restrict",
        help="Schedule hour and day delays strictly within this calendar's working hours.",
    )
    collect_reply_early_end = fields.Boolean(
        string="Cancel main workflow when triggered?",
        default=False,
    )
    participant_ids = fields.One2many(
        comodel_name="marketing.participant",
        inverse_name="campaign_id",
        string="Participants",
        copy=False,
    )
    running_participant_count = fields.Integer(compute="_compute_participant_counts")
    completed_participant_count = fields.Integer(compute="_compute_participant_counts")
    total_participant_count = fields.Integer(
        string="Total Participants",
        compute="_compute_participant_counts",
    )
    test_participant_count = fields.Integer(
        string="Tests",
        compute="_compute_participant_counts",
    )
    view_coordinates = fields.Json(
        string="Canvas Coordinates",
        default=lambda self: {"trigger": {"x": 80, "y": 240}, "trigger_flag": {"x": 430, "y": 240}},
    )
    is_admin_and_debug = fields.Boolean(compute="_compute_is_admin_and_debug")

    # ------------------------------------------------------------------
    # Mail helper
    # ------------------------------------------------------------------

    def _mail_get_partner_fields(self, introspect_fields: bool = False) -> list[str]:
        return ["responsible_partner_id"]

    # ------------------------------------------------------------------
    # Computed fields & onchanges
    # ------------------------------------------------------------------

    @api.depends("model_id")
    def _compute_enroll_unique_field_id(self) -> None:
        for camp in self:
            if (
                camp.enroll_unique_field_id
                and camp.enroll_unique_field_id.model_id != camp.model_id
            ):
                camp.enroll_unique_field_id = False

    @api.depends("model_name")
    @api.depends_context("uid")
    def _compute_blacklisted_enroll_type(self) -> None:
        is_admin = self.env.is_admin()
        for camp in self:
            blocked: list[str] = []
            if camp.model_name not in _ENROLL_ACTION_TARGET_MODELS:
                blocked.append("action")
            if not is_admin and camp.enroll_type != "webhook":
                blocked.append("webhook")
            camp.blacklisted_enroll_type = blocked

    @api.depends("mailing_filter_ids")
    def _compute_enroll_domain(self) -> None:
        for camp in self:
            if camp.mailing_filter_ids:
                parts = [
                    parse_domain_expr(self.env, flt.mailing_domain)
                    for flt in camp.mailing_filter_ids
                ]
                camp.enroll_domain = repr(combine_or_domains(parts))
            elif not camp.enroll_domain:
                camp.enroll_domain = "[]"

    @api.depends("model_name", "enroll_domain")
    def _compute_enroll_recipients_count(self) -> None:
        for camp in self:
            if not camp.model_name or camp.model_name not in self.env:
                camp.enroll_recipients_count = 0
                continue
            try:
                dom = parse_domain_expr(self.env, camp.enroll_domain)
                camp.enroll_recipients_count = self.env[camp.model_name].search_count(dom)
            except Exception:  # noqa: BLE001
                camp.enroll_recipients_count = 0

    @api.depends("enroll_type", "model_id")
    def _compute_enroll_date_fields(self) -> None:
        for camp in self:
            if camp.enroll_type in ("date", "anniversary"):
                if (
                    camp.enroll_date_field_id
                    and camp.enroll_date_field_id.model_id != camp.model_id
                ):
                    camp.enroll_date_field_id = False
                if camp.enroll_date_delay_number is False:
                    camp.enroll_date_delay_number = 0
                if not camp.enroll_date_delay_type:
                    camp.enroll_date_delay_type = "hours"
                if not camp.enroll_date_delay_order:
                    camp.enroll_date_delay_order = "after"
            else:
                camp.enroll_date_field_id = False
                camp.enroll_date_delay_number = 0
                camp.enroll_date_delay_type = False
                camp.enroll_date_delay_order = False

    @api.depends("enroll_type")
    def _compute_enroll_action_type(self) -> None:
        for camp in self:
            if camp.enroll_type == "action":
                if not camp.enroll_action_type:
                    camp.enroll_action_type = "subscribe"
            else:
                camp.enroll_action_type = False

    @api.depends("enroll_type", "enroll_action_type")
    def _compute_mailing_list_ids(self) -> None:
        for camp in self:
            if camp.enroll_type != "action" or camp.enroll_action_type != "subscribe":
                camp.mailing_list_ids = False

    @api.depends("model_name")
    def _compute_mailing_filter_ids(self) -> None:
        for camp in self:
            if camp.mailing_filter_ids:
                m_name = camp.model_name
                camp.mailing_filter_ids = camp.mailing_filter_ids.filtered(
                    lambda f, mn=m_name: f.mailing_model_name == mn
                )

    @api.depends("enroll_type", "webhook_uuid", "state")
    def _compute_webhook_url(self) -> None:
        base_url = self.get_base_url().rstrip("/")
        for camp in self:
            if camp.enroll_type == "webhook" and isinstance(camp.id, int) and camp.webhook_uuid:
                suffix = "" if camp.state == "running" else "/test"
                camp.webhook_url = (
                    f"{base_url}/mkauto/webhook/{camp.id}/{camp.webhook_uuid}{suffix}"
                )
            else:
                camp.webhook_url = False

    @api.depends("utm_campaign_id")
    def _compute_mass_mailing_count(self) -> None:
        utm_ids = self.mapped("utm_campaign_id").ids
        grouped = {}
        if utm_ids:
            rows = self.env["mailing.mailing"]._read_group(
                domain=[
                    ("campaign_id", "in", utm_ids),
                    ("mailing_type", "=", "mail"),
                    ("is_template", "=", False),
                ],
                groupby=["campaign_id"],
                aggregates=["__count"],
            )
            grouped = {row[0].id: row[1] for row in rows}
        for camp in self:
            camp.mass_mailing_count = grouped.get(camp.utm_campaign_id.id, 0)

    @api.depends("utm_campaign_id")
    def _compute_link_tracker_click_count(self) -> None:
        utm_ids = self.mapped("utm_campaign_id").ids
        grouped = {}
        if utm_ids:
            rows = self.env["link.tracker.click"]._read_group(
                domain=[("campaign_id", "in", utm_ids)],
                groupby=["campaign_id"],
                aggregates=["__count"],
            )
            grouped = {row[0].id: row[1] for row in rows}
        for camp in self:
            camp.link_tracker_click_count = grouped.get(camp.utm_campaign_id.id, 0)

    @api.depends("last_sync_date", "state", "marketing_activity_ids.require_sync")
    def _compute_require_sync(self) -> None:
        for camp in self:
            camp.require_sync = bool(
                camp.last_sync_date
                and camp.state == "running"
                and any(camp.marketing_activity_ids.mapped("require_sync"))
            )

    @api.depends("participant_ids.state", "participant_ids.is_test")
    def _compute_participant_counts(self) -> None:
        for camp in self:
            camp.running_participant_count = 0
            camp.completed_participant_count = 0
            camp.total_participant_count = 0
            camp.test_participant_count = 0
        persisted = self.filtered(lambda c: isinstance(c.id, int))
        if not persisted:
            return
        rows = self.env.execute_query(
            SQL(
                """
                SELECT
                    campaign_id,
                    COUNT(*) FILTER (WHERE COALESCE(is_test, FALSE) = FALSE AND state = 'running'),
                    COUNT(*) FILTER (
                        WHERE COALESCE(is_test, FALSE) = FALSE AND state = 'completed'
                    ),
                    COUNT(*) FILTER (WHERE COALESCE(is_test, FALSE) = TRUE)
                FROM marketing_participant
                WHERE campaign_id = ANY(%s)
                GROUP BY campaign_id
                """,
                persisted.ids,
            )
        )
        by_id = {r[0]: r[1:] for r in rows}
        for camp in persisted:
            running, completed, tests = by_id.get(camp.id, (0, 0, 0))
            camp.running_participant_count = running
            camp.completed_participant_count = completed
            camp.total_participant_count = running + completed
            camp.test_participant_count = tests

    @api.depends_context("uid")
    def _compute_is_admin_and_debug(self) -> None:
        flag = bool(self.env.is_admin() and self.env.user.has_group("base.group_no_one"))
        for camp in self:
            camp.is_admin_and_debug = flag

    @api.onchange("model_id")
    def _onchange_model_id_warn(self):
        self.enroll_domain = "[]"
        if self.enroll_type == "action" and self.model_name not in _ENROLL_ACTION_TARGET_MODELS:
            self.enroll_type = "domain"
        if self.marketing_activity_ids:
            return {
                "warning": {
                    "title": self.env._("Target Model Changed"),
                    "message": self.env._(
                        "Existing workflow steps may reference fields or mailings designed for "
                        "the previous target model. Review or replace them before starting."
                    ),
                }
            }
        return None

    @api.onchange("enroll_type")
    def _onchange_enroll_type_reset_reenroll(self) -> None:
        if self.enroll_type == "domain":
            self.enroll_multiple = False

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------

    @api.constrains("enroll_domain", "model_id", "model_name")
    def _check_restricted_domain(self) -> None:
        for camp in self:
            m_name = camp.model_id.model or camp.model_name
            if m_name:
                assert_domain_not_restricted(self.env, m_name, camp.enroll_domain)

    @api.constrains("mailing_filter_ids", "model_name")
    def _check_mailing_filter_model(self) -> None:
        for camp in self:
            m_name = camp.model_name
            bad = camp.mailing_filter_ids.filtered(
                lambda f, mn=m_name: f.mailing_model_name != mn
            )
            if bad:
                raise ValidationError(
                    self.env._(
                        "All selected Dynamic Lists must target the same model as the campaign."
                    )
                )

    @api.constrains("enroll_unique_field_id", "model_id")
    def _check_unique_field(self) -> None:
        for camp in self:
            fld = camp.enroll_unique_field_id
            if not fld:
                continue
            if (
                fld.model_id != camp.model_id
                or not fld.store
                or fld.ttype not in DEDUP_ALLOWED_TYPES
            ):
                raise ValidationError(
                    self.env._(
                        "Deduplication field must be a stored char, text, integer, selection, "
                        "or many2one field on the target model."
                    )
                )

    @api.constrains("enroll_type", "enroll_date_field_id", "enroll_date_delay_number", "model_id")
    def _check_date_trigger(self) -> None:
        for camp in self:
            if camp.enroll_type in ("date", "anniversary"):
                fld = camp.enroll_date_field_id
                if fld and (
                    fld.model_id != camp.model_id
                    or not fld.store
                    or fld.ttype not in DATE_ALLOWED_TYPES
                ):
                    raise ValidationError(
                        self.env._(
                            "Enrollment date field must be a stored date or datetime field on "
                            "the target model."
                        )
                    )
                if (camp.enroll_date_delay_number or 0) < 0:
                    raise ValidationError(
                        self.env._("Enrollment date delay must be zero or greater.")
                    )

    @api.constrains("enroll_type", "model_name")
    def _check_action_target_model(self) -> None:
        for camp in self:
            if (
                camp.enroll_type == "action"
                and camp.model_name not in _ENROLL_ACTION_TARGET_MODELS
            ):
                raise ValidationError(
                    self.env._(
                        "Mailing list subscription triggers are only supported for Contacts."
                    )
                )

    @api.constrains("view_coordinates")
    def _check_view_coordinates(self) -> None:
        for camp in self:
            assert_valid_coordinates(self.env, camp.view_coordinates, CAMPAIGN_COORD_KEYS)

    # ------------------------------------------------------------------
    # CRUD & Admin Webhook Guards
    # ------------------------------------------------------------------

    def _assert_webhook_admin(self, message: str | None = None) -> None:
        if not self.env.is_admin():
            raise AccessError(
                message
                or self.env._(
                    "Only System Administrators may configure, modify, or rotate webhook triggers."
                )
            )

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        for vals in vals_list:
            if vals.get("enroll_type") == "webhook" or vals.get("webhook_allow_create"):
                self._assert_webhook_admin()
            if vals.get("webhook_log_calls"):
                self._assert_webhook_admin()
            vals.setdefault("is_auto_campaign", True)
            if not vals.get("utm_campaign_id"):
                raw_title = vals.get("campaign_title") or vals.get("title") or vals.get("name")
                if not raw_title:
                    vals["title"] = self.env._("Untitled Campaign")
                    vals["name"] = vals["title"]
                else:
                    vals.setdefault("title", raw_title)
                    vals.setdefault("name", raw_title)
            if vals.get("active") is False:
                vals["state"] = "stopped"
        return super().create(vals_list)

    def write(self, vals: dict) -> bool:
        if "enroll_type" in vals:
            target_type = vals["enroll_type"]
            if target_type == "webhook" or any(c.enroll_type == "webhook" for c in self):
                self._assert_webhook_admin()
        if "model_id" in vals and any(c.enroll_type == "webhook" for c in self):
            self._assert_webhook_admin()
        if "webhook_allow_create" in vals or "webhook_uuid" in vals or "webhook_log_calls" in vals:
            self._assert_webhook_admin()
        if vals.get("active") is False:
            vals = dict(vals, state="stopped")
        if vals.get("enroll_type") == "domain":
            vals = dict(vals, enroll_multiple=False)
        return super().write(vals)

    def copy(self, default: dict | None = None):
        self.ensure_one()
        copy_defaults = dict(default or {})
        base_title = self.title or self.name or self.env._("Campaign")
        new_title = copy_defaults.pop("title", None) or copy_defaults.pop("name", None) or (
            self.env._("%(title)s (copy)", title=base_title)
        )
        new_utm = self.utm_campaign_id.copy({
            "title": new_title,
            "name": new_title,
            "is_auto_campaign": True,
        })
        copy_defaults.update({
            "utm_campaign_id": new_utm.id,
            "state": "draft",
            "last_sync_date": False,
            "cron_enroll_failure_dt": False,
            "cron_activities_failure_dt": False,
            "webhook_uuid": str(uuid4()),
        })
        clone = super().copy(copy_defaults)

        # Clone mailings first so activities point at fresh UTM-scoped copies
        mailing_map: dict[int, int] = {}
        old_acts = self.marketing_activity_ids.sorted(key=lambda a: (a.id,))
        for act in old_acts:
            if act.mass_mailing_id and act.mass_mailing_id.id not in mailing_map:
                copied_mail = act.mass_mailing_id.copy({
                    "campaign_id": clone.utm_campaign_id.id,
                    "use_in_marketing_automation": True,
                    "state": "done",
                })
                mailing_map[act.mass_mailing_id.id] = copied_mail.id

        # Create activity clones preserving parent & triggering_activity pointers
        act_map: dict[int, models.Model] = {}
        for act in old_acts:
            copied_sa_id = act.server_action_id.id
            if act.server_action_id and act.server_action_id.state in (
                "object_write",
                "next_activity",
            ):
                copied_sa_id = act.server_action_id.copy().id
            act_map[act.id] = act.with_context(mkauto_allow_temp_root_trigger=True).copy({
                "campaign_id": clone.id,
                "parent_id": False,
                "triggering_activity_id": False,
                "mass_mailing_id": mailing_map.get(act.mass_mailing_id.id, False),
                "server_action_id": copied_sa_id,
                "require_sync": False,
            })
        for act in old_acts:
            patch: dict = {}
            if act.parent_id and act.parent_id.id in act_map:
                patch["parent_id"] = act_map[act.parent_id.id].id
            if act.triggering_activity_id and act.triggering_activity_id.id in act_map:
                patch["triggering_activity_id"] = act_map[act.triggering_activity_id.id].id
            if patch:
                act_map[act.id].with_context(
                    mkauto_bypass_parent_lock=True,
                    mkauto_allow_temp_root_trigger=True,
                ).write(patch)
        return clone

    # ------------------------------------------------------------------
    # Lifecycle & Smart Button Actions
    # ------------------------------------------------------------------

    def action_start_campaign(self) -> bool:
        for camp in self:
            void_structs = camp.marketing_activity_ids.filtered(
                lambda a: a.activity_type == "structure"
                and a.interval_number == 0
                and a.trigger_type in ("begin", "activity")
            )
            if void_structs:
                void_structs._unlink_activity()
            if not camp.marketing_activity_ids:
                raise ValidationError(
                    self.env._(
                        "Configure at least one workflow step before starting the campaign."
                    )
                )
            bad_roots = camp.marketing_activity_ids.filtered(
                lambda a: not a.parent_id and a.trigger_type not in ("begin", "collect_reply")
            )
            if bad_roots:
                raise ValidationError(
                    self.env._(
                        "Top-level step(s) need a valid start trigger before starting: %(names)s.",
                        names=", ".join(bad_roots.mapped("name")),
                    )
                )
            camp.write({"state": "running"})

        cron = self.env.ref(
            "marketing_automation.ir_cron_campaign_sync_participants",
            raise_if_not_found=False,
        )
        if cron:
            cron.sudo()._trigger()
        return True

    def action_stop_campaign(self) -> bool:
        self.write({"state": "stopped"})
        return True

    def action_rotate_webhook_uuid(self) -> bool:
        self._assert_webhook_admin()
        for camp in self:
            camp.write({"webhook_uuid": str(uuid4())})
        return True

    def action_view_webhook_logs(self) -> dict:
        self._assert_webhook_admin()
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Webhook Logs"),
            "res_model": "ir.logging",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("name", "=", f"mkauto.webhook.{self.id}")],
        }

    def action_view_mailings(self) -> dict:
        self.ensure_one()
        list_view = self.env.ref("marketing_automation.mailing_mailing_view_list_mkauto")
        form_view = self.env.ref("marketing_automation.mailing_mailing_view_form_mkauto")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Marketing Automation Mailings"),
            "res_model": "mailing.mailing",
            "view_mode": "list,form",
            "views": [(list_view.id, "list"), (form_view.id, "form")],
            "domain": [
                ("campaign_id", "=", self.utm_campaign_id.id),
                ("mailing_type", "=", "mail"),
                ("is_template", "=", False),
            ],
            "context": {
                "default_campaign_id": self.utm_campaign_id.id,
                "default_mailing_model_id": self.model_id.id,
                "default_mailing_type": "mail",
                "default_use_in_marketing_automation": True,
                "create": True,
            },
        }

    def action_view_tracker_statistics(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Link Statistics"),
            "res_model": "link.tracker",
            "view_mode": "graph,pivot,list,form",
            "views": [(False, "graph"), (False, "pivot"), (False, "list"), (False, "form")],
            "domain": [("campaign_id", "=", self.utm_campaign_id.id)],
            "context": {"create": False},
        }

    def action_view_participants(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Participants"),
            "res_model": "marketing.participant",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("is_test", "=", False)],
            "context": {
                "search_default_campaign_id": self.id,
                "default_campaign_id": self.id,
                "create": False,
            },
        }

    def action_view_tests(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Test Participants"),
            "res_model": "marketing.participant",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("is_test", "=", True)],
            "context": {
                "search_default_campaign_id": self.id,
                "default_campaign_id": self.id,
                "default_is_test": True,
                "create": False,
            },
        }

    # ------------------------------------------------------------------
    # Enrollment, Synchronization & Execution
    # ------------------------------------------------------------------

    def _create_initial_traces(self, participants) -> None:
        """Create scheduled root ('begin') traces for newly enrolled participants."""
        self.ensure_one()
        roots = self.marketing_activity_ids.filtered(
            lambda a: not a.parent_id and a.trigger_type == "begin"
        )
        if not roots or not participants:
            return
        now = fields.Datetime.now()
        vals_batch: list[dict] = []
        earliest = None
        for part in participants:
            for root in roots:
                due = plan_schedule_datetime(
                    now,
                    root.interval_number,
                    root.interval_type,
                    calendar=self.scheduling_calendar_id,
                )
                vals_batch.append({
                    "participant_id": part.id,
                    "activity_id": root.id,
                    "state": "scheduled",
                    "schedule_date": due,
                })
                if earliest is None or due < earliest:
                    earliest = due
        self.env["marketing.trace"].create(vals_batch)
        if earliest:
            cron = self.env.ref(
                "marketing_automation.ir_cron_campaign_execute_activities",
                raise_if_not_found=False,
            )
            if cron:
                cron.sudo()._trigger(earliest)

    def _enroll_record_ids(
        self,
        record_ids: list[int],
        *,
        is_test: bool = False,
        anniversary_dt: datetime | None = None,
        manual: bool = False,
    ):
        """Enroll target record IDs applying deduplication and re-enrollment rules."""
        self.ensure_one()
        if not record_ids:
            return self.env["marketing.participant"]
        unique_candidates = list(dict.fromkeys(int(rid) for rid in record_ids if rid))
        target_model = self.env[self.model_name].sudo()
        valid_records = target_model.browse(unique_candidates).exists()
        if not valid_records:
            return self.env["marketing.participant"]

        if not is_test:
            manual_re_enroll = bool(
                manual and self.enroll_multiple and self.enroll_type != "domain"
            )
            existing_dom = [
                ("campaign_id", "=", self.id),
                ("is_test", "=", False),
            ]
            if manual:
                if not manual_re_enroll:
                    existing_dom.append(("state", "in", ("running", "completed", "rejected")))
                else:
                    existing_dom.append(("state", "=", "running"))
            existing_parts = self.env["marketing.participant"].sudo().search(existing_dom)
            block_ids = (not manual_re_enroll) if manual else (not self.enroll_multiple)
            if block_ids:
                seen_ids = set(existing_parts.mapped("res_id"))
                valid_records = valid_records.filtered(lambda r: r.id not in seen_ids)
                if self.enroll_unique_field_id and valid_records:
                    fname = self.enroll_unique_field_id.name
                    ftype = self.enroll_unique_field_id.ttype
                    seen_vals = set()
                    if existing_parts:
                        old_recs = target_model.browse(existing_parts.mapped("res_id")).exists()
                        for orec in old_recs:
                            oval = orec[fname].id if ftype == "many2one" else orec[fname]
                            if oval not in (False, None, ""):
                                seen_vals.add(oval)
                    filtered = target_model
                    for cand in valid_records:
                        cval = cand[fname].id if ftype == "many2one" else cand[fname]
                        if ftype == "many2one" and not cval:
                            continue
                        if cval not in (False, None, "") and cval in seen_vals:
                            continue
                        if cval not in (False, None, ""):
                            seen_vals.add(cval)
                        filtered |= cand
                    valid_records = filtered
            elif manual:
                seen_ids = set(existing_parts.mapped("res_id"))
                valid_records = valid_records.filtered(lambda r: r.id not in seen_ids)
            elif anniversary_dt is not None:
                year_start = datetime(anniversary_dt.year, 1, 1)
                next_year_start = datetime(anniversary_dt.year + 1, 1, 1)
                already_this_year = set(
                    existing_parts.filtered(
                        lambda p: p.anniversary_dt
                        and year_start <= p.anniversary_dt < next_year_start
                    ).mapped("res_id")
                )
                valid_records = valid_records.filtered(lambda r: r.id not in already_this_year)

        if not valid_records:
            return self.env["marketing.participant"]

        part_vals = [
            {
                "campaign_id": self.id,
                "res_id": rec.id,
                "state": "running",
                "is_test": is_test,
                "anniversary_dt": anniversary_dt if anniversary_dt else False,
            }
            for rec in valid_records
        ]
        created = self.env["marketing.participant"].sudo().create(part_vals)
        self._create_initial_traces(created)
        return created

    def _enroll_reference_datetime(self, now: datetime) -> datetime:
        """Return the date reference for Date/Anniversary enrollment.

        The delay before enrollment is added to now; the delay after enrollment is
        subtracted from now (the baseline offset table).
        """
        reverse = self.enroll_date_delay_order != "before"
        return plan_schedule_datetime(
            now,
            self.enroll_date_delay_number or 0,
            self.enroll_date_delay_type or "hours",
            reverse=reverse,
        )

    @staticmethod
    def _anniversary_day_month_matches(rec_date, ref_date) -> bool:
        """Match the record month/day against the reference month/day.

        A 29 February record matches a 1 March reference in a non-leap year; in a leap
        year only the 29 February reference matches it.
        """
        if not rec_date:
            return False
        if (rec_date.month, rec_date.day) == (ref_date.month, ref_date.day):
            return True
        return (
            (rec_date.month, rec_date.day) == (2, 29)
            and (ref_date.month, ref_date.day) == (3, 1)
            and not calendar.isleap(ref_date.year)
        )

    def _compute_matching_record_ids(
        self, now: datetime, limit: int | None = None, ref_dt: datetime | None = None
    ) -> list[int]:
        """Evaluate enrollment criteria for Filter, Date, or Anniversary campaigns."""
        self.ensure_one()
        target_model = self.env[self.model_name].sudo()
        base_dom = parse_domain_expr(self.env, self.enroll_domain)

        if self.enroll_type == "domain":
            return target_model.search(base_dom, limit=limit).ids

        if self.enroll_type in ("date", "anniversary") and self.enroll_date_field_id:
            fname = self.enroll_date_field_id.name
            ftype = self.enroll_date_field_id.ttype
            ref_dt = ref_dt or self._enroll_reference_datetime(now)
            ref_date = ref_dt.date()

            if self.enroll_type == "date":
                if ftype == "datetime":
                    day_start = datetime.combine(ref_date, time.min)
                    day_end = day_start + timedelta(days=1)
                    dom = [*base_dom, (fname, ">=", day_start), (fname, "<", day_end)]
                else:
                    dom = [*base_dom, (fname, "=", ref_date)]
                return target_model.search(dom, limit=limit).ids

            # Anniversary: match the record month/day against the reference month/day
            candidates = target_model.search([*base_dom, (fname, "!=", False)])
            matched: list[int] = []
            for rec in candidates:
                val = rec[fname]
                rec_date = val.date() if isinstance(val, datetime) else val
                if self._anniversary_day_month_matches(rec_date, ref_date):
                    matched.append(rec.id)
                    if limit and len(matched) >= limit:
                        break
            return matched

        return []

    def action_synchronize_participants(self, batch_size: int | None = None) -> int:
        """Sync participants for domain, date, and anniversary campaigns."""
        limit = batch_size or (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("marketing.trace.batch.size", default=500)
        )
        now = fields.Datetime.now()
        enrolled_total = 0
        for camp in self:
            if camp.enroll_type not in ("domain", "date", "anniversary"):
                continue
            target_model = self.env[camp.model_name].sudo()
            # 1. Detect deleted or non-matching running non-test participants
            running_parts = self.env["marketing.participant"].sudo().search([
                ("campaign_id", "=", camp.id),
                ("is_test", "=", False),
                ("state", "=", "running"),
            ])
            if running_parts:
                existing_ids = set(
                    target_model.with_context(active_test=False)
                    .browse(running_parts.mapped("res_id"))
                    .exists()
                    .ids
                )
                unlinked_parts = running_parts.filtered(
                    lambda p, eids=existing_ids: p.res_id not in eids
                )
                if unlinked_parts:
                    unlinked_parts.action_set_unlinked()
                surviving = running_parts - unlinked_parts
                if surviving and camp.enroll_type == "domain":
                    dom = parse_domain_expr(self.env, camp.enroll_domain)
                    still_matching = set(
                        target_model.search([("id", "in", surviving.mapped("res_id")), *dom]).ids
                    )
                    rejected_parts = surviving.filtered(
                        lambda p, sm=still_matching: p.res_id not in sm
                    )
                    if rejected_parts:
                        rejected_parts.action_set_rejected()

            # 2. Enroll newly matching candidates
            ann_dt = (
                camp._enroll_reference_datetime(now)
                if camp.enroll_type == "anniversary"
                else None
            )
            matching_ids = camp._compute_matching_record_ids(now, limit=limit, ref_dt=ann_dt)
            created = camp._enroll_record_ids(matching_ids, anniversary_dt=ann_dt)
            enrolled_total += len(created)
            camp.write({"last_sync_date": now, "cron_enroll_failure_dt": False})
        return enrolled_total

    def sync_participants(self, batch_size: int | None = None) -> int:
        """Deprecated compatibility alias for action_synchronize_participants."""
        return self.action_synchronize_participants(batch_size=batch_size)

    def action_execute_activities(self, batch_size: int | None = None) -> int:
        total = 0
        for camp in self:
            total += camp.marketing_activity_ids.execute(batch_size=batch_size)
            if camp.cron_activities_failure_dt:
                camp.write({"cron_activities_failure_dt": False})
        return total

    def execute_activities(self, batch_size: int | None = None) -> int:
        """Deprecated compatibility alias for action_execute_activities."""
        return self.action_execute_activities(batch_size=batch_size)

    def action_synchronize_traces(self, batch_size: int | None = None) -> int:
        """Recalculate modified delays and create missing traces for new steps."""
        now = fields.Datetime.now()
        trace_model = self.env["marketing.trace"].sudo()
        updated_count = 0

        for camp in self:
            # 1. Recalculate future scheduled traces on activities flagged require_sync
            dirty_acts = camp.marketing_activity_ids.filtered("require_sync")
            if dirty_acts:
                future_traces = trace_model.search([
                    ("activity_id", "in", dirty_acts.ids),
                    ("state", "=", "scheduled"),
                    ("schedule_date", "!=", False),
                    ("schedule_date", ">", now),
                    ("participant_id.state", "=", "running"),
                ])
                if future_traces:
                    future_traces._update_schedule_date()
                    updated_count += len(future_traces)

            # 2. Generate missing traces for eligible running/completed non-test participants
            parts = self.env["marketing.participant"].sudo().search([
                ("campaign_id", "=", camp.id),
                ("is_test", "=", False),
                ("state", "in", ("running", "completed")),
            ])
            calendar = camp.scheduling_calendar_id
            for act in camp.marketing_activity_ids.sorted(key=lambda a: (a.id,)):
                existing_part_ids = set(
                    trace_model.search([("activity_id", "=", act.id)]).mapped("participant_id").ids
                )
                candidates = parts.filtered(
                    lambda p, ep=existing_part_ids: p.id not in ep
                )
                if not candidates:
                    continue

                if not act.parent_id and act.trigger_type == "begin":
                    for part in candidates:
                        due = plan_schedule_datetime(
                            now, act.interval_number, act.interval_type, calendar=calendar
                        )
                        trace_model.create({
                            "participant_id": part.id,
                            "activity_id": act.id,
                            "state": "scheduled",
                            "schedule_date": due,
                        })
                        if part.state == "completed":
                            part.action_set_running()
                        updated_count += 1
                elif act.parent_id:
                    parent_traces = trace_model.search([
                        ("activity_id", "=", act.parent_id.id),
                        ("participant_id", "in", candidates.ids),
                        ("state", "=", "processed"),
                    ])
                    for p_trace in parent_traces:
                        part = p_trace.participant_id
                        trig_trace = False
                        if act.triggering_activity_id:
                            trig_act = act.triggering_activity_id
                            trig_trace = part.trace_ids.filtered(
                                lambda t, ta=trig_act: t.activity_id == ta
                            )[:1]
                        evts = trig_trace._processed_trigger_set() if trig_trace else set()
                        neg_pos = NEGATIVE_TO_POSITIVE_TRIGGER.get(act.trigger_type)
                        if neg_pos and neg_pos in evts:
                            continue
                        anchor = p_trace.schedule_date or now
                        is_pos_mail = (
                            act.activity_type != "split"
                            and act.trigger_type in MAIL_INTERACTION_TRIGGERS
                            and act.trigger_type not in NEGATIVE_TO_POSITIVE_TRIGGER
                        )
                        if is_pos_mail and act.trigger_type not in evts:
                            due = False
                        else:
                            due = plan_schedule_datetime(
                                anchor, act.interval_number, act.interval_type, calendar=calendar
                            )
                        trace_model.create({
                            "participant_id": part.id,
                            "activity_id": act.id,
                            "parent_id": p_trace.id,
                            "triggering_trace_id": trig_trace.id if trig_trace else False,
                            "state": "scheduled",
                            "schedule_date": due,
                        })
                        if part.state == "completed":
                            part.action_set_running()
                        updated_count += 1

            camp.action_set_synchronized()
        return updated_count

    def action_set_synchronized(self) -> bool:
        now = fields.Datetime.now()
        self.write({"last_sync_date": now})
        self.mapped("marketing_activity_ids").write({"require_sync": False})
        return True

    def action_add_participants_manually(
        self, model_name: str, record_ids: list[int]
    ) -> dict:
        """Manually enroll target records from list/form actions or webhook endpoints."""
        self.ensure_one()
        if model_name != self.model_name:
            raise ValidationError(
                self.env._(
                    "Campaign '%(camp)s' targets %(expected)s, not %(got)s.",
                    camp=self.name,
                    expected=self.model_name,
                    got=model_name,
                )
            )
        extra_dom = parse_domain_expr(self.env, self.enroll_domain)
        if extra_dom:
            eligible_ids = (
                self.env[model_name]
                .sudo()
                .search([("id", "in", list(record_ids)), *extra_dom])
                .ids
            )
        else:
            eligible_ids = list(record_ids)
        created = self._enroll_record_ids(eligible_ids, manual=True)
        return {
            "enrolled_count": len(created),
            "participant_ids": created.ids,
            "campaign_name": self.name,
        }

    # ------------------------------------------------------------------
    # Scheduled Jobs
    # ------------------------------------------------------------------

    @api.model
    def _cron_synchronize_participants(self, batch_size: int | None = None) -> int:
        now = fields.Datetime.now()
        cutoff = now - timedelta(hours=1)
        delay_hours = max(
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("marketing_automation.cron_sync_delay_hours", default=6),
            0,
        )
        write_cutoff = now - timedelta(hours=delay_hours)
        campaigns = self.search(
            [
                ("active", "=", True),
                ("state", "=", "running"),
                ("enroll_type", "in", ("domain", "date", "anniversary")),
                ("marketing_activity_ids", "!=", False),
                "|",
                ("cron_enroll_failure_dt", "=", False),
                ("cron_enroll_failure_dt", "<=", cutoff),
                "|",
                ("last_sync_date", "=", False),
                ("write_date", "<=", write_cutoff),
            ],
            order="write_date asc, id asc",
        )
        auto_commit = not modules.module.current_test
        total = 0
        for camp in campaigns:
            try:
                camp.write({"cron_enroll_failure_dt": fields.Datetime.now()})
                if auto_commit:
                    self.env.cr.commit()
                with self.env.cr.savepoint():
                    total += camp.action_synchronize_participants(batch_size=batch_size)
                if auto_commit:
                    self.env.cr.commit()
            except Exception as exc:  # noqa: BLE001
                _logger.exception("Participant sync failed for campaign %s", camp.id)
                camp.message_post(
                    body=self.env._("Participant synchronization failed: %(err)s", err=str(exc))
                )
                if auto_commit:
                    self.env.cr.commit()
        return total

    @api.model
    def _cron_execute_activities(self, batch_size: int | None = None) -> int:
        cutoff = fields.Datetime.now() - timedelta(hours=1)
        campaigns = self.search([
            ("active", "=", True),
            ("state", "=", "running"),
            ("marketing_activity_ids", "!=", False),
            "|",
            ("cron_activities_failure_dt", "=", False),
            ("cron_activities_failure_dt", "<=", cutoff),
        ])
        auto_commit = not modules.module.current_test
        total = 0
        for camp in campaigns:
            try:
                with self.env.cr.savepoint():
                    total += camp.action_execute_activities(batch_size=batch_size)
                if auto_commit:
                    self.env.cr.commit()
            except Exception as exc:  # noqa: BLE001
                _logger.exception("Activity execution failed for campaign %s", camp.id)
                camp.write({"cron_activities_failure_dt": fields.Datetime.now()})
                camp.message_post(
                    body=self.env._("Scheduled activity execution failed: %(err)s", err=str(exc))
                )
                if auto_commit:
                    self.env.cr.commit()
        return total

    # ------------------------------------------------------------------
    # Visual Flow Builder RPCs & Auto-Layout
    # ------------------------------------------------------------------

    def _prepare_step_vals(self, step_type: str, values: dict | None = None) -> dict:
        self.ensure_one()
        vals = dict(values or {})
        vals["campaign_id"] = self.id
        if step_type == "delay":
            vals.setdefault("activity_type", "structure")
            vals.setdefault("interval_number", 1)
            vals.setdefault("interval_type", "hours")
        elif step_type == "trigger":
            vals.setdefault("activity_type", "structure")
            vals.setdefault("trigger_type", "wait_value")
        elif step_type in ("object_write", "next_activity"):
            self.env["ir.actions.server"].check_access("create")
            sa = self.env["ir.actions.server"].create({
                "name": (
                    self.env._("Update Record")
                    if step_type == "object_write"
                    else self.env._("Create an Activity")
                ),
                "model_id": self.model_id.id,
                "state": step_type,
            })
            vals["activity_type"] = "action"
            vals["server_action_id"] = sa.id
        elif step_type == "action":
            self.env["ir.actions.server"].check_access("create")
            vals["activity_type"] = "action"
        elif step_type == "log_note":
            vals["activity_type"] = "log_note"
            vals.setdefault("log_note_body", "")
        elif step_type == "subscribe_to_list":
            vals["activity_type"] = "subscribe_to_list"
            vals.setdefault("subscribe_to_list_action", "add")
        elif step_type == "split":
            vals["activity_type"] = "split"
        else:
            vals["activity_type"] = "mail"
        return vals

    def _shift_subtree_x(self, root_act, delta_x: int) -> None:
        nodes = root_act | root_act._collect_child_activities()
        for node in nodes:
            coords = dict(node.view_coordinates or {})
            for key, pt in coords.items():
                coords[key] = {"x": pt["x"] + delta_x, "y": pt["y"]}
            node.write({"view_coordinates": coords})

    def add_step_after(
        self,
        step_type: str,
        marketing_activity_id: int | bool = False,
        values: dict | None = None,
        is_split_no: bool = False,
        is_reply_root: bool = False,
    ) -> dict:
        """Append a step after the specified activity (or after Campaign Start / Reply Path)."""
        self.ensure_one()
        parent = (
            self.env["marketing.activity"].browse(marketing_activity_id)
            if marketing_activity_id
            else self.env["marketing.activity"]
        )
        if not parent and step_type in ("split", "trigger"):
            raise ValidationError(
                self.env._(
                    "If/Else Splits and Condition Delays cannot be added directly as the first "
                    "root step. Insert a Delay or Email step first."
                )
            )
        if (
            parent
            and step_type == "delay"
            and parent.activity_type == "structure"
            and parent.interval_number == 0
        ):
            parent.write({
                "interval_number": (values or {}).get("interval_number", 1),
                "interval_type": (values or {}).get("interval_type", "hours"),
            })
            self.action_sort_steps()
            return self.action_edit_step(parent.id, "delay")

        vals = self._prepare_step_vals(step_type, values)
        if parent:
            vals["parent_id"] = parent.id
            vals["is_split_no"] = bool(is_split_no and parent.activity_type == "split")
            if step_type == "trigger":
                upstream_mail = parent if parent.activity_type == "mail" else (
                    parent._collect_upstream_mail_activities()[:1]
                )
                if upstream_mail:
                    vals["trigger_type"] = "mail_open"
                    vals["triggering_activity_id"] = upstream_mail.id
                else:
                    vals["trigger_type"] = "wait_value"
            else:
                vals.setdefault("trigger_type", "activity")
        else:
            vals["parent_id"] = False
            vals["trigger_type"] = "collect_reply" if is_reply_root else "begin"

        created = self.env["marketing.activity"].create(vals)
        self.action_sort_steps()
        return self.action_edit_step(created.id, step_type)

    def add_step_before(
        self,
        step_type: str,
        marketing_activity_id: int,
        after_fake_step_type: str | bool = False,
        values: dict | None = None,
    ) -> dict:
        """Insert a step ahead of an existing activity (or between composite sub-nodes)."""
        self.ensure_one()
        target = self.env["marketing.activity"].browse(marketing_activity_id)
        if not target.exists() or target.campaign_id != self:
            raise ValidationError(self.env._("Target workflow step was not found."))

        is_root = not target.parent_id
        if is_root and not after_fake_step_type and step_type in ("split", "trigger"):
            raise ValidationError(
                self.env._(
                    "If/Else Splits and Condition Delays cannot be inserted directly as the "
                    "first root step."
                )
            )

        if step_type == "split":
            sibling_count = len(
                target.parent_id.child_ids
                if target.parent_id
                else self.marketing_activity_ids.filtered(
                    lambda a: not a.parent_id and a.trigger_type == target.trigger_type
                )
            )
            if not after_fake_step_type and sibling_count > 1:
                raise ValidationError(
                    self.env._(
                        "An If/Else Split cannot be inserted directly ahead of multiple "
                        "parallel branches."
                    )
                )

        # Merge Delay into target when unoccupied and inserting before main activity
        if step_type == "delay" and target.interval_number == 0 and after_fake_step_type != "delay":
            target.write({
                "interval_number": (values or {}).get("interval_number", 1),
                "interval_type": (values or {}).get("interval_type", "hours"),
            })
            self.action_sort_steps()
            return self.action_edit_step(target.id, "delay")

        # Merge Condition Delay into target when unoccupied (and not root without delay)
        if (
            step_type == "trigger"
            and not is_root
            and not target._has_condition_delay_node()
            and not after_fake_step_type
            and target.activity_type != "split"
        ):
            upstream = target._collect_upstream_mail_activities()[:1]
            patch = (
                {"trigger_type": "mail_open", "triggering_activity_id": upstream.id}
                if upstream
                else {"trigger_type": "wait_value"}
            )
            target.write(patch)
            self.action_sort_steps()
            return self.action_edit_step(target.id, "trigger")

        # Promote root delay to a root structure node when inserting after_fake_step_type='delay'
        if after_fake_step_type == "delay" and target.interval_number > 0:
            promoted = self.env["marketing.activity"].create({
                "campaign_id": self.id,
                "activity_type": "structure",
                "parent_id": target.parent_id.id or False,
                "is_split_no": target.is_split_no,
                "trigger_type": target.trigger_type,
                "triggering_activity_id": target.triggering_activity_id.id or False,
                "wait_value_domain": target.wait_value_domain,
                "interval_number": target.interval_number,
                "interval_type": target.interval_type,
            })
            target.with_context(mkauto_bypass_parent_lock=True).write({
                "parent_id": promoted.id,
                "is_split_no": False,
                "trigger_type": "activity",
                "triggering_activity_id": False,
                "wait_value_domain": "[]",
                "interval_number": 0,
            })

        # Insert fresh intermediate activity between target.parent_id and target
        vals = self._prepare_step_vals(step_type, values)
        vals["parent_id"] = target.parent_id.id or False
        vals["is_split_no"] = target.is_split_no
        if not target.parent_id:
            vals["trigger_type"] = target.trigger_type
        elif step_type == "trigger":
            upstream = target.parent_id if target.parent_id.activity_type == "mail" else (
                target.parent_id._collect_upstream_mail_activities()[:1]
            )
            if upstream:
                vals["trigger_type"] = "mail_open"
                vals["triggering_activity_id"] = upstream.id
            else:
                vals["trigger_type"] = "wait_value"
        else:
            vals["trigger_type"] = "activity"

        mid = self.env["marketing.activity"].create(vals)
        target_patch = {
            "parent_id": mid.id,
            "is_split_no": False,
        }
        if target.trigger_type in ("begin", "collect_reply"):
            target_patch["trigger_type"] = "activity"
        target.with_context(mkauto_bypass_parent_lock=True).write(target_patch)
        self._shift_subtree_x(target, _X_STEP)
        self.action_sort_steps()
        return self.action_edit_step(mid.id, step_type)

    def add_forking_step(
        self,
        step_type: str,
        marketing_activity_id: int | bool = False,
        after_fake_step_type: str | bool = False,
        values: dict | None = None,
        is_reply_root: bool = False,
    ) -> dict:
        """Create a parallel sibling branch from an existing node or composite sub-node."""
        self.ensure_one()
        if not marketing_activity_id:
            return self.add_step_after(step_type, False, values=values, is_reply_root=is_reply_root)
        target = self.env["marketing.activity"].browse(marketing_activity_id)
        if after_fake_step_type == "delay" and target.interval_number > 0:
            promoted = self.env["marketing.activity"].create({
                "campaign_id": self.id,
                "activity_type": "structure",
                "parent_id": target.parent_id.id or False,
                "is_split_no": target.is_split_no,
                "trigger_type": target.trigger_type,
                "triggering_activity_id": target.triggering_activity_id.id or False,
                "interval_number": target.interval_number,
                "interval_type": target.interval_type,
            })
            target.with_context(mkauto_bypass_parent_lock=True).write({
                "parent_id": promoted.id,
                "is_split_no": False,
                "trigger_type": "activity",
                "triggering_activity_id": False,
                "interval_number": 0,
            })
            return self.add_step_after(step_type, promoted.id, values=values)
        return self.add_step_after(step_type, target.id, values=values)

    def action_create_step(self, step_type: str, values: dict | None = None) -> dict:
        """Open a streamlined creation modal for a given step type."""
        self.ensure_one()
        return self.action_edit_step(False, step_type, extra_context=values or {})

    def action_edit_step(
        self,
        activity_id: int | bool,
        step_type: str = "mail",
        extra_context: dict | None = None,
    ) -> dict:
        """Return a modal act_window pointing at the tailored step configuration form."""
        self.ensure_one()
        act = self.env["marketing.activity"].browse(activity_id) if activity_id else None
        if act and step_type in ("object_write", "next_activity") or (
            act
            and step_type == "activity"
            and act.activity_type == "action"
            and act.server_action_id
            and act.server_action_id.state in ("object_write", "next_activity")
        ):
            sa = act.server_action_id
            view_ref = (
                "marketing_automation.ir_actions_server_view_form_update_record"
                if sa.state == "object_write"
                else "marketing_automation.ir_actions_server_view_form_create_activity"
            )
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Create Step"),
                "res_model": "ir.actions.server",
                "res_id": sa.id,
                "view_mode": "form",
                "views": [(self.env.ref(view_ref).id, "form")],
                "target": "new",
                "context": {
                    "is_modal": True,
                    "default_model_id": self.model_id.id,
                    "mkauto_activity_id": act.id,
                    "canExpand": False,
                },
            }

        resolved = step_type
        if act and step_type == "activity":
            resolved = act.activity_type

        view_map = {
            "mail": "marketing_automation.marketing_activity_view_form_mail",
            "delay": "marketing_automation.marketing_activity_view_form_delay",
            "trigger": "marketing_automation.marketing_activity_view_form_trigger",
            "split": "marketing_automation.marketing_activity_view_form_split",
            "log_note": "marketing_automation.marketing_activity_view_form_log_note",
            "subscribe_to_list": "marketing_automation.marketing_activity_view_form_subscribe",
            "action": "marketing_automation.marketing_activity_view_form_action",
        }
        xmlid = view_map.get(resolved, "marketing_automation.marketing_activity_view_form_mail")
        ctx = {
            "default_campaign_id": self.id,
            "mkauto_step_type": resolved,
            "canExpand": False,
            **(extra_context or {}),
        }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Create Step"),
            "res_model": "marketing.activity",
            "res_id": act.id if act else False,
            "view_mode": "form",
            "views": [(self.env.ref(xmlid).id, "form")],
            "target": "new",
            "context": ctx,
        }

    def action_sort_steps(self) -> bool:
        """Auto-arrange campaign nodes and END flags into a crisp horizontal tree."""
        for camp in self:
            self._sort_single_campaign_steps(camp)
        return True

    @api.model
    def _sort_single_campaign_steps(self, camp) -> None:
        acts = camp.marketing_activity_ids.sorted(
            key=lambda a: (a.is_split_no, a.interval_standardized, a.id)
        )
        children_by_parent: dict[int, list] = {}
        for act in acts:
            if act.parent_id:
                children_by_parent.setdefault(act.parent_id.id, []).append(act)

        def sub_slots(act) -> list[str]:
            slots: list[str] = []
            if act._has_condition_delay_node():
                slots.append("trigger")
            if act.interval_number > 0:
                slots.append("delay")
            if act.activity_type != "structure":
                slots.append("activity")
            return slots or ["activity"]

        def leaf_span(act) -> int:
            kids = children_by_parent.get(act.id, [])
            if act.activity_type == "split":
                yes_kids = [k for k in kids if not k.is_split_no]
                no_kids = [k for k in kids if k.is_split_no]
                y_span = sum(leaf_span(k) for k in yes_kids) if yes_kids else 1
                n_span = sum(leaf_span(k) for k in no_kids) if no_kids else 1
                return y_span + n_span
            if not kids:
                return 1
            return sum(leaf_span(k) for k in kids)

        act_coords: dict[int, dict] = {}

        def layout_node(act, start_x: int, top_row: float) -> float:
            span = leaf_span(act)
            slots = sub_slots(act)
            cur_x = start_x
            kids = children_by_parent.get(act.id, [])
            next_x = start_x + len(slots) * _X_STEP

            coords: dict[str, dict] = {}
            if act.activity_type == "split":
                yes_kids = [k for k in kids if not k.is_split_no]
                no_kids = [k for k in kids if k.is_split_no]
                row_cursor = top_row
                yes_centers: list[float] = []
                if yes_kids:
                    for kid in yes_kids:
                        yes_centers.append(layout_node(kid, next_x, row_cursor))
                        row_cursor += leaf_span(kid)
                else:
                    y_pos = row_cursor * _Y_ROW + 102
                    coords["yes_branch_flag"] = {"x": next_x, "y": int(y_pos)}
                    yes_centers.append(row_cursor * _Y_ROW + 80)
                    row_cursor += 1
                no_centers: list[float] = []
                if no_kids:
                    for kid in no_kids:
                        no_centers.append(layout_node(kid, next_x, row_cursor))
                        row_cursor += leaf_span(kid)
                else:
                    n_pos = row_cursor * _Y_ROW + 102
                    coords["no_branch_flag"] = {"x": next_x, "y": int(n_pos)}
                    no_centers.append(row_cursor * _Y_ROW + 80)
                center_y = (yes_centers[0] + no_centers[-1]) / 2.0
            elif kids:
                row_cursor = top_row
                kid_centers: list[float] = []
                for kid in kids:
                    kid_centers.append(layout_node(kid, next_x, row_cursor))
                    row_cursor += leaf_span(kid)
                center_y = (kid_centers[0] + kid_centers[-1]) / 2.0
            else:
                center_y = (top_row + (span - 1) / 2.0) * _Y_ROW + 80
                coords["flag"] = {"x": next_x, "y": int(center_y) + 22}

            for slot in slots:
                coords[slot] = {"x": cur_x, "y": int(center_y)}
                cur_x += _X_STEP
            act_coords[act.id] = coords
            return center_y

        main_roots = [a for a in acts if not a.parent_id and a.trigger_type != "collect_reply"]
        reply_roots = [a for a in acts if not a.parent_id and a.trigger_type == "collect_reply"]

        camp_coords: dict[str, dict] = {}
        start_x = 80
        row = 0.0
        if main_roots:
            centers = []
            for root in main_roots:
                centers.append(layout_node(root, start_x + _X_STEP, row))
                row += leaf_span(root)
            trigger_y = int((centers[0] + centers[-1]) / 2.0)
            camp_coords["trigger"] = {"x": start_x, "y": trigger_y}
        else:
            trigger_y = 240
            camp_coords["trigger"] = {"x": start_x, "y": trigger_y}
            camp_coords["trigger_flag"] = {"x": start_x + _X_STEP, "y": trigger_y}
            row = 1.8

        has_reply_coord = bool((camp.view_coordinates or {}).get("reply_trigger"))
        if reply_roots or has_reply_coord:
            reply_row = max(row + 0.5, 1.8)
            if reply_roots:
                r_centers = []
                for r_root in reply_roots:
                    r_centers.append(layout_node(r_root, start_x + _X_STEP, reply_row))
                    reply_row += leaf_span(r_root)
                camp_coords["reply_trigger"] = {
                    "x": start_x,
                    "y": int((r_centers[0] + r_centers[-1]) / 2.0),
                }
            else:
                ry = int(reply_row * _Y_ROW + 80)
                camp_coords["reply_trigger"] = {"x": start_x, "y": ry}
                camp_coords["reply_trigger_flag"] = {"x": start_x + _X_STEP, "y": ry}

        camp.write({"view_coordinates": camp_coords})
        for act in acts:
            if act.id in act_coords:
                act.write({"view_coordinates": act_coords[act.id]})

    def action_enable_reply_path(self) -> dict:
        """Attach the Global Reply Path starter node beneath Campaign Start."""
        self.ensure_one()
        coords = dict(self.view_coordinates or {})
        if "reply_trigger" not in coords:
            base_x = coords.get("trigger", {}).get("x", 80)
            coords["reply_trigger"] = {"x": base_x, "y": 540}
            coords["reply_trigger_flag"] = {"x": base_x + _X_STEP, "y": 540}
            self.write({"view_coordinates": coords})
            self.action_sort_steps()
        return self.view_coordinates

    def action_open_trigger_modal(self) -> dict:
        """Return the Define a Trigger modal action for this campaign."""
        self.ensure_one()
        view = self.env.ref("marketing_automation.marketing_campaign_view_form_trigger")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Define a Trigger"),
            "res_model": "marketing.campaign",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
        }

    @api.model
    def can_create_server_action(self) -> bool:
        """Return whether the active user may create server action steps."""
        return bool(self.env["ir.actions.server"].has_access("create"))

    def action_open_reply_modal(self) -> dict:
        """Return the Configure Reply Path modal action for this campaign."""
        self.ensure_one()
        view = self.env.ref("marketing_automation.marketing_campaign_view_form_reply_trigger")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Configure Reply Path"),
            "res_model": "marketing.campaign",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {"dialog_size": "medium"},
        }
