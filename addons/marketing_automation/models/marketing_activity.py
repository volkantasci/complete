# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import logging
from datetime import timedelta

from markupsafe import Markup, escape
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL

from .domain_guard import (
    ACTIVITY_COORD_KEYS,
    INTERVAL_UNIT_SELECTION,
    MAIL_INTERACTION_TRIGGERS,
    NEGATIVE_TO_POSITIVE_TRIGGER,
    UNIT_TO_HOURS,
    assert_domain_not_restricted,
    assert_valid_coordinates,
    parse_domain_expr,
    plan_schedule_datetime,
)

_logger = logging.getLogger(__name__)

INTERACTION_UI_LABELS: dict[str, str] = {
    "mail_open": "Opened",
    "mail_not_open": "Not opened",
    "mail_reply": "Replied",
    "mail_not_reply": "Not replied",
    "mail_click": "Clicked in",
    "mail_not_click": "Not clicked in",
    "mail_bounce": "Bounced on",
}


class MarketingActivity(models.Model):
    _name = "marketing.activity"
    _description = "Marketing Activity"
    _order = "interval_standardized, id asc"

    _log_note_requires_body = models.Constraint(
        "CHECK(activity_type != 'log_note' OR log_note_body IS NOT NULL)",
        "A Log Note step must contain note text.",
    )
    _subscribe_requires_list = models.Constraint(
        "CHECK(activity_type != 'subscribe_to_list' OR "
        "(subscribe_to_list_id IS NOT NULL AND subscribe_to_list_action IS NOT NULL))",
        "An Update Subscription step requires both a mailing list and an action.",
    )
    _collect_reply_must_be_root = models.Constraint(
        "CHECK(trigger_type != 'collect_reply' OR parent_id IS NULL)",
        "Global Reply Path steps cannot have a parent activity.",
    )

    name = fields.Char(
        string="Activity Name",
        compute="_compute_name",
        store=True,
        readonly=False,
    )
    description = fields.Html(
        string="Description",
        compute="_compute_description",
        sanitize=False,
    )
    campaign_id = fields.Many2one(
        comodel_name="marketing.campaign",
        string="Campaign",
        required=True,
        ondelete="cascade",
        index=True,
    )
    utm_campaign_id = fields.Many2one(
        comodel_name="utm.campaign",
        related="campaign_id.utm_campaign_id",
        readonly=True,
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        related="campaign_id.model_id",
        readonly=True,
    )
    model_name = fields.Char(
        related="campaign_id.model_id.model",
        readonly=True,
    )
    activity_type = fields.Selection(
        selection=[
            ("mail", "Email"),
            ("action", "Server Action"),
            ("split", "Split"),
            ("structure", "Structure"),
            ("subscribe_to_list", "Mailing List Subscription"),
            ("log_note", "Log Note"),
        ],
        string="Activity Type",
        required=True,
        default="mail",
    )
    mass_mailing_id = fields.Many2one(
        comodel_name="mailing.mailing",
        string="Mailing",
        compute="_compute_mass_mailing_id",
        store=True,
        readonly=False,
        index="btree_not_null",
        domain=(
            "[('campaign_id', '=', utm_campaign_id), "
            "('mailing_type', '=', mass_mailing_id_mailing_type), "
            "('is_template', '=', False)]"
        ),
    )
    campaign_mass_mailing_count = fields.Integer(
        related="campaign_id.mass_mailing_count",
        readonly=True,
    )
    mass_mailing_id_mailing_type = fields.Selection(
        selection=[("mail", "Email")],
        compute="_compute_mass_mailing_id_mailing_type",
        store=True,
        readonly=True,
    )
    server_action_id = fields.Many2one(
        comodel_name="ir.actions.server",
        string="Server Action",
        compute="_compute_server_action_id",
        store=True,
        readonly=False,
        ondelete="restrict",
        index=True,
        domain="[('model_id', '=', model_id)]",
    )
    server_action_state = fields.Selection(
        related="server_action_id.state",
        readonly=True,
    )
    split_domain = fields.Char(string="Split Filter", default="[]")
    is_split_no = fields.Boolean(string="No Branch", default=False)
    log_note_body = fields.Text(string="Note to Log")
    subscribe_to_list_id = fields.Many2one(
        comodel_name="mailing.list",
        string="Mailing List",
        ondelete="restrict",
        index=True,
    )
    subscribe_to_list_action = fields.Selection(
        selection=[("add", "Add"), ("remove", "Remove")],
        string="Behavior",
        compute="_compute_subscribe_to_list_action",
        store=True,
        readonly=False,
    )
    interval_number = fields.Integer(string="Wait for", default=0)
    interval_type = fields.Selection(
        selection=INTERVAL_UNIT_SELECTION,
        string="Delay Unit",
        default="hours",
        required=True,
    )
    interval_standardized = fields.Integer(
        string="Standardized Delay (Hours)",
        compute="_compute_interval_standardized",
        store=True,
        readonly=True,
    )
    validity_duration = fields.Boolean(
        string="Time limit",
        default=False,
        help="Cancel pending executions once the configured window passes after scheduling.",
    )
    validity_duration_number = fields.Integer(string="Valid for", default=0)
    validity_duration_type = fields.Selection(
        selection=INTERVAL_UNIT_SELECTION,
        string="Validity Unit",
        default="hours",
        required=True,
    )
    activity_domain = fields.Char(string="Activity Filter", default="[]")
    parent_id = fields.Many2one(
        comodel_name="marketing.activity",
        string="Parent Activity",
        ondelete="cascade",
        index=True,
        domain="[('id', 'in', allowed_parent_ids)]",
    )
    child_ids = fields.One2many(
        comodel_name="marketing.activity",
        inverse_name="parent_id",
        string="Child Activities",
    )
    allowed_parent_ids = fields.Many2many(
        comodel_name="marketing.activity",
        compute="_compute_allowed_parent_ids",
    )
    trigger_type = fields.Selection(
        selection=[
            ("begin", "Beginning of workflow"),
            ("activity", "After another activity"),
            ("collect_reply", "Global reply"),
            ("wait_value", "Wait for filter match"),
            ("mail_open", "Mail: opened"),
            ("mail_not_open", "Mail: not opened"),
            ("mail_reply", "Mail: replied"),
            ("mail_not_reply", "Mail: not replied"),
            ("mail_click", "Mail: clicked"),
            ("mail_not_click", "Mail: not clicked"),
            ("mail_bounce", "Mail: bounced"),
        ],
        string="Trigger Type",
        default="begin",
        required=True,
    )
    trigger_category = fields.Selection(
        selection=[("mail", "Email")],
        compute="_compute_trigger_category",
    )
    trigger_type_category = fields.Selection(
        selection=[("domain", "Filter"), ("interaction", "Interaction")],
        string="Condition Mode",
        compute="_compute_trigger_type_category",
        inverse="_inverse_trigger_type_category",
    )
    trigger_type_ui = fields.Selection(
        selection=[
            ("open", "Opened"),
            ("not_open", "Not opened"),
            ("reply", "Replied"),
            ("not_reply", "Not replied"),
            ("click", "Clicked"),
            ("not_click", "Not clicked"),
            ("bounce", "Bounced"),
        ],
        string="On",
        compute="_compute_trigger_type_ui",
        inverse="_inverse_trigger_type_ui",
    )
    allowed_trigger_type_ui = fields.Json(compute="_compute_allowed_trigger_type_ui")
    trigger_category_ui = fields.Selection(
        selection=[("mail", "Email")],
        compute="_compute_trigger_category",
    )
    triggering_activity_id = fields.Many2one(
        comodel_name="marketing.activity",
        string="Triggering Activity",
        ondelete="set null",
        index="btree_not_null",
        domain="[('id', 'in', triggering_activity_allowed_ids)]",
        help="Upstream email step whose recipient reaction drives this condition.",
    )
    triggering_activity_allowed_ids = fields.Many2many(
        comodel_name="marketing.activity",
        compute="_compute_triggering_activity_allowed_ids",
    )
    triggered_activity_ids = fields.One2many(
        comodel_name="marketing.activity",
        inverse_name="triggering_activity_id",
        string="Triggered Activities",
    )
    can_be_triggering_activity = fields.Boolean(
        compute="_compute_can_be_triggering_activity",
        search="_search_can_be_triggering_activity",
    )
    wait_value_domain = fields.Char(string="Wait Condition", default="[]")
    require_sync = fields.Boolean(string="Require Sync", default=False, copy=False)
    trace_ids = fields.One2many(
        comodel_name="marketing.trace",
        inverse_name="activity_id",
        string="Traces",
        copy=False,
    )
    processed = fields.Integer(compute="_compute_statistics")
    rejected = fields.Integer(compute="_compute_statistics")
    total_sent = fields.Integer(compute="_compute_statistics")
    total_click = fields.Integer(compute="_compute_statistics")
    total_open = fields.Integer(compute="_compute_statistics")
    total_reply = fields.Integer(compute="_compute_statistics")
    total_bounce = fields.Integer(compute="_compute_statistics")
    statistics_graph_data = fields.Char(compute="_compute_statistics_graph_data")
    view_coordinates = fields.Json(string="Canvas Coordinates", default=dict)

    # ------------------------------------------------------------------
    # Computed fields
    # ------------------------------------------------------------------

    @api.depends(
        "activity_type",
        "mass_mailing_id.subject",
        "subscribe_to_list_id.name",
        "server_action_id.name",
        "server_action_id.state",
        "log_note_body",
    )
    def _compute_name(self) -> None:
        for act in self:
            if act.activity_type == "mail":
                if not act.name or act.name == "Send Email":
                    subj = (act.mass_mailing_id.subject or "").strip()
                    if subj:
                        act.name = subj if subj.lower().startswith("send ") else f"Send {subj}"
                    else:
                        act.name = self.env._("Send Email")
            elif act.activity_type == "log_note":
                act.name = act.name or self.env._("Log Note")
            elif act.activity_type == "subscribe_to_list":
                act.name = act.name or self.env._("Update Subscription")
            elif act.activity_type == "split":
                act.name = act.name or self.env._("If/Else Split")
            elif act.activity_type == "structure":
                act.name = act.name or self.env._("Workflow Step")
            elif act.activity_type == "action":
                sa = act.server_action_id
                if sa and sa.state == "object_write":
                    act.name = act.name or self.env._("Update Record")
                elif sa and sa.state == "next_activity":
                    act.name = act.name or self.env._("Create an Activity")
                else:
                    act.name = (sa.name if sa else "") or act.name or self.env._("Server Action")

    @api.depends(
        "activity_type",
        "mass_mailing_id.subject",
        "log_note_body",
        "subscribe_to_list_id.name",
        "subscribe_to_list_action",
        "server_action_id.name",
        "server_action_id.state",
        "server_action_id.update_field_id.field_description",
        "server_action_id.activity_type_id.name",
        "server_action_id.activity_user_id.name",
        "trigger_type",
        "triggering_activity_id.name",
        "triggering_activity_id.mass_mailing_id.subject",
        "split_domain",
    )
    def _compute_description(self) -> None:
        for act in self:
            if act.activity_type == "mail":
                subj = act.mass_mailing_id.subject or self.env._("Configure email")
                act.description = Markup("<span>%s</span>") % escape(subj)
            elif act.activity_type == "log_note":
                snippet = (act.log_note_body or "").strip()
                if len(snippet) > 40:
                    snippet = snippet[:37] + "..."
                act.description = Markup("<span>%s %s</span>") % (
                    escape(self.env._("Log on record:")),
                    escape(snippet or "..."),
                )
            elif act.activity_type == "subscribe_to_list":
                list_name = act.subscribe_to_list_id.name or self.env._("list")
                if act.subscribe_to_list_action == "remove":
                    prefix = self.env._("Remove participant from")
                else:
                    prefix = self.env._("Add participant to")
                act.description = Markup(
                    '<span>%s <span class="o_ma_dynamic_field">%s</span></span>'
                ) % (escape(prefix), escape(list_name))
            elif act.activity_type == "action":
                sa = act.server_action_id
                if not sa:
                    act.description = Markup("<span>%s</span>") % escape(
                        self.env._("Select server action")
                    )
                elif sa.state == "object_write":
                    fld = sa.update_field_id.field_description or self.env._("record")
                    act.description = Markup("<span>%s %s</span>") % (
                        escape(self.env._("Update")),
                        escape(fld),
                    )
                elif sa.state == "next_activity":
                    atype = sa.activity_type_id.name or self.env._("Activity")
                    assignee = sa.activity_user_id.name
                    if assignee:
                        act.description = Markup("<span>%s for %s</span>") % (
                            escape(atype),
                            escape(assignee),
                        )
                    else:
                        act.description = Markup("<span>%s</span>") % escape(atype)
                else:
                    act.description = Markup("<span>%s</span>") % escape(sa.name or "")
            elif act.activity_type == "split":
                if act.triggering_activity_id and act.trigger_type in MAIL_INTERACTION_TRIGGERS:
                    verb = INTERACTION_UI_LABELS.get(act.trigger_type, "Matched")
                    target_label = (
                        act.triggering_activity_id.mass_mailing_id.subject
                        or act.triggering_activity_id.name
                    )
                    act.description = Markup('<span>%s "%s"</span>') % (
                        escape(verb),
                        escape(target_label),
                    )
                else:
                    act.description = Markup("<span>%s</span>") % escape(
                        self.env._("Matches filter rules")
                    )
            else:
                act.description = False

    @api.depends("activity_type")
    def _compute_mass_mailing_id_mailing_type(self) -> None:
        for act in self:
            act.mass_mailing_id_mailing_type = "mail" if act.activity_type == "mail" else False

    @api.depends("activity_type", "mass_mailing_id_mailing_type")
    def _compute_mass_mailing_id(self) -> None:
        for act in self:
            if act.activity_type != "mail":
                act.mass_mailing_id = False
            elif (
                act.mass_mailing_id
                and act.mass_mailing_id.mailing_type != act.mass_mailing_id_mailing_type
            ):
                act.mass_mailing_id = False

    @api.depends("activity_type")
    def _compute_server_action_id(self) -> None:
        for act in self:
            if act.activity_type != "action":
                act.server_action_id = False

    @api.depends("activity_type")
    def _compute_subscribe_to_list_action(self) -> None:
        for act in self:
            if act.activity_type == "subscribe_to_list":
                if not act.subscribe_to_list_action:
                    act.subscribe_to_list_action = "add"
            else:
                act.subscribe_to_list_action = False

    @api.depends("interval_number", "interval_type")
    def _compute_interval_standardized(self) -> None:
        for act in self:
            factor = UNIT_TO_HOURS.get(act.interval_type or "hours", 1)
            act.interval_standardized = int(act.interval_number or 0) * factor

    @api.depends("campaign_id.marketing_activity_ids")
    def _compute_allowed_parent_ids(self) -> None:
        for act in self:
            siblings = act.campaign_id.marketing_activity_ids
            if act.id:
                descendants = act._collect_child_activities()
                siblings = siblings - act - descendants
            act.allowed_parent_ids = siblings

    @api.depends("trigger_type")
    def _compute_trigger_category(self) -> None:
        for act in self:
            act.trigger_category = (
                "mail" if act.trigger_type in MAIL_INTERACTION_TRIGGERS else False
            )
            act.trigger_category_ui = act.trigger_category

    @api.depends("activity_type", "trigger_type", "triggering_activity_id")
    def _compute_trigger_type_category(self) -> None:
        for act in self:
            if act.activity_type == "split":
                is_inter = bool(
                    act.trigger_type in MAIL_INTERACTION_TRIGGERS or act.triggering_activity_id
                )
                act.trigger_type_category = "interaction" if is_inter else "domain"
            else:
                act.trigger_type_category = (
                    "domain" if act.trigger_type == "wait_value" else "interaction"
                )

    def _inverse_trigger_type_category(self) -> None:
        for act in self:
            if act.trigger_type_category == "domain":
                act.triggering_activity_id = False
                if act.activity_type == "split":
                    act.trigger_type = "activity" if act.parent_id else "begin"
                else:
                    act.trigger_type = "wait_value"
            else:
                if act.trigger_type not in MAIL_INTERACTION_TRIGGERS:
                    act.trigger_type = "mail_open"
                if not act.triggering_activity_id and act.triggering_activity_allowed_ids:
                    act.triggering_activity_id = act.triggering_activity_allowed_ids[-1]

    @api.depends("trigger_type")
    def _compute_trigger_type_ui(self) -> None:
        for act in self:
            if act.trigger_type and act.trigger_type.startswith("mail_"):
                act.trigger_type_ui = act.trigger_type.removeprefix("mail_")
            else:
                act.trigger_type_ui = False

    def _inverse_trigger_type_ui(self) -> None:
        for act in self:
            if act.trigger_type_ui:
                act.trigger_type = f"mail_{act.trigger_type_ui}"

    @api.depends("activity_type")
    def _compute_allowed_trigger_type_ui(self) -> None:
        for act in self:
            if act.activity_type == "split":
                act.allowed_trigger_type_ui = ["open", "reply", "click", "bounce"]
            else:
                act.allowed_trigger_type_ui = [
                    "open",
                    "not_open",
                    "reply",
                    "not_reply",
                    "click",
                    "not_click",
                    "bounce",
                ]

    @api.depends("campaign_id.marketing_activity_ids", "parent_id")
    def _compute_triggering_activity_allowed_ids(self) -> None:
        for act in self:
            ancestors = act._collect_upstream_mail_activities()
            if not ancestors:
                act_id = act.id
                ancestors = act.campaign_id.marketing_activity_ids.filtered(
                    lambda a, aid=act_id: a.activity_type == "mail" and a.id != aid
                )
            act.triggering_activity_allowed_ids = ancestors

    @api.depends("activity_type")
    def _compute_can_be_triggering_activity(self) -> None:
        for act in self:
            act.can_be_triggering_activity = act.activity_type == "mail"

    @api.model
    def _search_can_be_triggering_activity(self, operator: str, value) -> list:
        truthy = bool(value) if operator in ("=", "in") else not bool(value)
        return [("activity_type", "=" if truthy else "!=", "mail")]

    def _compute_statistics(self) -> None:
        for act in self:
            act.processed = 0
            act.rejected = 0
            act.total_sent = 0
            act.total_click = 0
            act.total_open = 0
            act.total_reply = 0
            act.total_bounce = 0
        persisted = self.filtered(lambda a: isinstance(a.id, int))
        if not persisted:
            return
        rows = self.env.execute_query(
            SQL(
                """
                SELECT
                    t.activity_id,
                    COUNT(DISTINCT t.id) FILTER (WHERE t.state = 'processed') AS processed,
                    COUNT(DISTINCT t.id) FILTER (WHERE t.state = 'rejected') AS rejected,
                    COUNT(mt.id) FILTER (
                        WHERE mt.trace_status IN ('sent', 'open', 'reply', 'bounce')
                    ) AS total_sent,
                    COUNT(mt.id) FILTER (
                        WHERE mt.trace_status IN ('open', 'reply')
                    ) AS total_open,
                    COUNT(mt.id) FILTER (
                        WHERE mt.links_click_datetime IS NOT NULL
                    ) AS total_click,
                    COUNT(mt.id) FILTER (WHERE mt.trace_status = 'reply') AS total_reply,
                    COUNT(mt.id) FILTER (WHERE mt.trace_status = 'bounce') AS total_bounce
                FROM marketing_trace t
                LEFT JOIN mailing_trace mt ON mt.marketing_trace_id = t.id
                WHERE t.activity_id = ANY(%s)
                  AND COALESCE(t.is_test, FALSE) = FALSE
                GROUP BY t.activity_id
                """,
                persisted.ids,
            )
        )
        by_id = {r[0]: r[1:] for r in rows}
        for act in persisted:
            stats = by_id.get(act.id)
            if stats:
                (
                    act.processed,
                    act.rejected,
                    act.total_sent,
                    act.total_open,
                    act.total_click,
                    act.total_reply,
                    act.total_bounce,
                ) = stats

    def _compute_statistics_graph_data(self) -> None:
        today = fields.Date.context_today(self)
        window_days = [today - timedelta(days=offset) for offset in range(14, -1, -1)]
        start_dt = fields.Datetime.to_datetime(window_days[0])
        persisted = self.filtered(lambda a: isinstance(a.id, int))
        counts: dict[tuple[int, object, str], int] = {}
        if persisted:
            rows = self.env.execute_query(
                SQL(
                    """
                    SELECT activity_id, DATE(schedule_date), state, COUNT(*)
                    FROM marketing_trace
                    WHERE activity_id = ANY(%s)
                      AND COALESCE(is_test, FALSE) = FALSE
                      AND state IN ('processed', 'rejected')
                      AND schedule_date >= %s
                    GROUP BY activity_id, DATE(schedule_date), state
                    """,
                    persisted.ids,
                    start_dt,
                )
            )
            for act_id, day_val, state_val, total in rows:
                counts[(act_id, day_val, state_val)] = total

        for act in self:
            success_pts = [
                {"x": d.isoformat(), "y": counts.get((act.id, d, "processed"), 0)}
                for d in window_days
            ]
            rejected_pts = [
                {"x": d.isoformat(), "y": counts.get((act.id, d, "rejected"), 0)}
                for d in window_days
            ]
            act.statistics_graph_data = json.dumps([
                {"key": "Success", "color": "#28A745", "values": success_pts},
                {"key": "Rejected", "color": "#D23f3A", "values": rejected_pts},
            ])

    # ------------------------------------------------------------------
    # Hierarchy helpers & constraints
    # ------------------------------------------------------------------

    def _collect_child_activities(self) -> models.Model:
        visited: set[int] = set(self.ids)
        frontier = self.mapped("child_ids")
        result = self.env["marketing.activity"]
        while frontier:
            fresh = frontier.filtered(lambda a: a.id not in visited)
            if not fresh:
                break
            visited.update(fresh.ids)
            result |= fresh
            frontier = fresh.mapped("child_ids")
        return result

    def _collect_upstream_mail_activities(self) -> models.Model:
        self.ensure_one()
        seen: set[int] = {self.id} if isinstance(self.id, int) else set()
        chain = self.env["marketing.activity"]
        cursor = self.parent_id
        while cursor and cursor.id not in seen:
            seen.add(cursor.id)
            if cursor.activity_type == "mail":
                chain |= cursor
            cursor = cursor.parent_id
        return chain

    @api.constrains("parent_id")
    def _check_parent_cycle(self) -> None:
        if self._has_cycle():
            raise ValidationError(
                self.env._("Workflow activities cannot form a circular parent loop.")
            )

    @api.constrains("triggering_activity_id", "trigger_type", "activity_type")
    def _check_triggering_activity(self) -> None:
        for act in self:
            trig = act.triggering_activity_id
            if trig:
                if trig.id == act.id:
                    raise ValidationError(
                        self.env._("An activity cannot be triggered by itself.")
                    )
                if trig.campaign_id != act.campaign_id:
                    raise ValidationError(
                        self.env._("Triggering activity must belong to the same campaign.")
                    )
                if trig.activity_type != "mail":
                    raise ValidationError(
                        self.env._("Triggering activity must be an Email step.")
                    )
                seen: set[int] = {act.id}
                cur = trig.triggering_activity_id
                while cur:
                    if cur.id in seen:
                        raise ValidationError(
                            self.env._("Triggering activities cannot form a cycle.")
                        )
                    seen.add(cur.id)
                    cur = cur.triggering_activity_id
            if act.trigger_type == "collect_reply" and act.parent_id:
                raise ValidationError(
                    self.env._("Global Reply Path steps must remain at the top level.")
                )
            if (
                not act.parent_id
                and act.trigger_type not in ("begin", "collect_reply")
                and not self.env.context.get("mkauto_allow_temp_root_trigger")
            ):
                raise ValidationError(
                    self.env._(
                        "Top-level step '%(step)s' cannot use a child trigger condition.",
                        step=act.name or act.id,
                    )
                )

    @api.constrains("activity_domain", "split_domain", "wait_value_domain", "campaign_id")
    def _check_activity_domains(self) -> None:
        for act in self:
            m_name = act.model_name
            if not m_name:
                continue
            assert_domain_not_restricted(self.env, m_name, act.activity_domain)
            assert_domain_not_restricted(self.env, m_name, act.split_domain)
            assert_domain_not_restricted(self.env, m_name, act.wait_value_domain)

    @api.constrains("interval_number", "validity_duration_number")
    def _check_non_negative_durations(self) -> None:
        for act in self:
            if act.interval_number < 0:
                raise ValidationError(self.env._("Step delay cannot be negative."))
            if act.validity_duration_number < 0:
                raise ValidationError(self.env._("Time limit duration cannot be negative."))

    @api.constrains("view_coordinates")
    def _check_view_coordinates(self) -> None:
        for act in self:
            assert_valid_coordinates(self.env, act.view_coordinates, ACTIVITY_COORD_KEYS)

    # ------------------------------------------------------------------
    # CRUD & sync marking
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list: list[dict]):
        for vals in vals_list:
            if vals.get("activity_type") == "log_note" and vals.get("log_note_body") is None:
                vals["log_note_body"] = ""
            if vals.get("activity_type") == "subscribe_to_list" and not vals.get(
                "subscribe_to_list_action"
            ):
                vals["subscribe_to_list_action"] = "add"
            camp_id = vals.get("campaign_id")
            if camp_id and "require_sync" not in vals:
                camp = self.env["marketing.campaign"].browse(camp_id)
                if camp.state == "running":
                    vals["require_sync"] = True
        records = super().create(vals_list)
        records._ensure_linked_mailing_metadata()
        return records

    def write(self, vals: dict) -> bool:
        if "parent_id" in vals and not self.env.context.get("mkauto_bypass_parent_lock"):
            new_parent = vals.get("parent_id") or False
            for act in self:
                if (act.parent_id.id or False) != new_parent:
                    real_traces = self.env["marketing.trace"].search_count([
                        ("activity_id", "=", act.id),
                        ("is_test", "=", False),
                    ])
                    if real_traces:
                        raise ValidationError(
                            self.env._(
                                "Cannot move step '%(step)s' to a different parent after "
                                "real participant traces exist.",
                                step=act.name,
                            )
                        )
        interval_changed = "interval_number" in vals or "interval_type" in vals
        res = super().write(vals)
        if interval_changed and "require_sync" not in vals:
            running_acts = self.filtered(lambda a: a.campaign_id.state == "running")
            if running_acts:
                super(MarketingActivity, running_acts).write({"require_sync": True})
        if "mass_mailing_id" in vals:
            self._ensure_linked_mailing_metadata()
        return res

    def _ensure_linked_mailing_metadata(self) -> None:
        for act in self.filtered(lambda a: a.activity_type == "mail" and a.mass_mailing_id):
            mailing = act.mass_mailing_id
            patch: dict = {}
            if not mailing.use_in_marketing_automation:
                patch["use_in_marketing_automation"] = True
            if act.utm_campaign_id and mailing.campaign_id != act.utm_campaign_id:
                patch["campaign_id"] = act.utm_campaign_id.id
            if act.model_id and mailing.mailing_model_id != act.model_id:
                patch["mailing_model_id"] = act.model_id.id
            if patch:
                mailing.sudo().write(patch)

    # ------------------------------------------------------------------
    # Step deletion from flow canvas
    # ------------------------------------------------------------------

    def _has_condition_delay_node(self) -> bool:
        self.ensure_one()
        if self.activity_type == "split":
            return False
        return self.trigger_type == "wait_value" or self.trigger_type in MAIL_INTERACTION_TRIGGERS

    def action_delete_current_step(self) -> dict:
        """Delete the sub-node identified by dialog context (for XML footer Remove buttons)."""
        self.ensure_one()
        step_type = self.env.context.get("mkauto_step_type", "activity")
        if step_type not in ("delay", "trigger"):
            step_type = "activity"
        return self.action_delete_step(step_type)

    def action_delete_step(self, step_type: str = "activity") -> dict:
        """Delete a single visual sub-node ('delay', 'trigger', or 'activity') cleanly."""
        self.ensure_one()
        if step_type == "delay":
            coords = dict(self.view_coordinates or {})
            coords.pop("delay", None)
            self.write({"interval_number": 0, "view_coordinates": coords})
            if self.activity_type == "structure" and not self._has_condition_delay_node():
                self._unlink_activity()
        elif step_type == "trigger":
            coords = dict(self.view_coordinates or {})
            coords.pop("trigger", None)
            reset_trigger = "activity" if self.parent_id else "begin"
            self.write({
                "trigger_type": reset_trigger,
                "triggering_activity_id": False,
                "wait_value_domain": "[]",
                "validity_duration": False,
                "validity_duration_number": 0,
                "view_coordinates": coords,
            })
            if self.activity_type == "structure" and self.interval_number == 0:
                self._unlink_activity()
        else:
            # Remove downstream triggers pointing at this activity first
            if self.triggered_activity_ids:
                for dep in self.triggered_activity_ids:
                    if dep.activity_type == "split":
                        dep.write({
                            "triggering_activity_id": False,
                            "trigger_type": "activity" if dep.parent_id else "begin",
                        })
                    else:
                        dep.action_delete_step("trigger")
            if self.interval_number > 0 or self._has_condition_delay_node():
                coords = dict(self.view_coordinates or {})
                coords.pop("activity", None)
                coords.pop("yes_branch_flag", None)
                coords.pop("no_branch_flag", None)
                self.write({
                    "activity_type": "structure",
                    "mass_mailing_id": False,
                    "server_action_id": False,
                    "log_note_body": False,
                    "subscribe_to_list_id": False,
                    "subscribe_to_list_action": False,
                    "split_domain": "[]",
                    "view_coordinates": coords,
                })
            else:
                self._unlink_activity()
        return {"type": "ir.actions.act_window_close"}

    def _unlink_activity(self) -> None:
        """Unlink activity records while reparenting direct children to surviving ancestors."""
        for act in self:
            parent = act.parent_id
            children = act.child_ids
            was_reply_root = not parent and act.trigger_type == "collect_reply"
            for child in children:
                keep_no = act.is_split_no if parent and parent.activity_type == "split" else False
                reparent_vals: dict = {
                    "parent_id": parent.id if parent else False,
                    "is_split_no": keep_no,
                }
                if not parent:
                    reparent_vals["trigger_type"] = "collect_reply" if was_reply_root else "begin"
                    reparent_vals["triggering_activity_id"] = False
                    reparent_vals["wait_value_domain"] = "[]"
                child.with_context(mkauto_bypass_parent_lock=True).write(reparent_vals)
            if act.triggered_activity_ids:
                act.triggered_activity_ids.write({
                    "triggering_activity_id": False,
                    "trigger_type": "activity",
                })
            act.unlink()

    # ------------------------------------------------------------------
    # Execution engine
    # ------------------------------------------------------------------

    def execute(self, domain=None, batch_size: int | None = None) -> int:
        """Execute due scheduled traces across these activities."""
        now = fields.Datetime.now()
        limit = batch_size or (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("marketing.execute.batch.size", default=500)
        )
        total_run = 0
        for act in self:
            search_dom = [
                ("activity_id", "=", act.id),
                ("state", "=", "scheduled"),
                ("schedule_date", "!=", False),
                ("schedule_date", "<=", now),
                ("participant_id.state", "=", "running"),
            ]
            if domain:
                search_dom.extend(domain)
            due_traces = self.env["marketing.trace"].search(search_dom, limit=limit)
            if due_traces:
                act.execute_on_traces(due_traces)
                total_run += len(due_traces)
        return total_run

    def execute_on_traces(self, traces) -> None:
        """Validate, filter, expire, and run this single activity over the given traces."""
        self.ensure_one()
        if not traces:
            return
        manual = bool(self.env.context.get("mkauto_manual_execute"))
        now = fields.Datetime.now()
        participants = traces.mapped("participant_id")

        # 1. Validity / time-limit expiry check (skipped on manual test Run)
        runnable = self.env["marketing.trace"]
        if self.validity_duration and not manual:
            expired = self.env["marketing.trace"]
            for trace in traces:
                if trace.schedule_date:
                    deadline = plan_schedule_datetime(
                        trace.schedule_date,
                        self.validity_duration_number,
                        self.validity_duration_type,
                    )
                    if now > deadline:
                        expired |= trace
                        continue
                runnable |= trace
            if expired:
                expired.action_set_canceled(
                    message=self.env._("Trace expired past its configured time limit."),
                    check_participant_completed=False,
                )
        else:
            runnable = traces

        if not runnable:
            participants.check_completed()
            return

        # 2. Target record existence & active check
        target_model = self.env[self.model_name].sudo()
        res_ids = list({t.res_id for t in runnable if t.res_id})
        existing_records = target_model.search([("id", "in", res_ids)])
        existing_ids = set(existing_records.ids)
        missing = runnable.filtered(lambda t: t.res_id not in existing_ids)
        if missing:
            missing.action_set_rejected(
                message=self.env._("Target record no longer exists or is archived."),
                check_participant_completed=False,
            )
            runnable -= missing

        if not runnable:
            participants.check_completed()
            return

        # 3. Wait-for-value domain check (unless manually triggered in test mode)
        if self.trigger_type == "wait_value" and not manual:
            wait_dom = parse_domain_expr(self.env, self.wait_value_domain)
            if wait_dom:
                run_ids = list({t.res_id for t in runnable})
                matched_wait_ids = set(
                    target_model.search([("id", "in", run_ids), *wait_dom]).ids
                )
                not_ready = runnable.filtered(lambda t: t.res_id not in matched_wait_ids)
                if not_ready:
                    not_ready.action_set_waiting()
                    runnable -= not_ready

        if not runnable:
            participants.check_completed()
            return

        # 4. Per-activity domain filter check
        act_dom = parse_domain_expr(self.env, self.activity_domain)
        if act_dom:
            run_ids = list({t.res_id for t in runnable})
            matched_ids = set(
                target_model.search([("id", "in", run_ids), *act_dom]).ids
            )
            rejected = runnable.filtered(lambda t: t.res_id not in matched_ids)
            if rejected:
                rejected.action_set_rejected(
                    message=self.env._("Record did not match the activity filter domain."),
                    check_participant_completed=False,
                )
                runnable -= rejected

        if not runnable:
            participants.check_completed()
            return

        # 5. Dispatch by activity_type
        handler = getattr(self, f"_execute_{self.activity_type}", None)
        if handler is None:
            runnable.action_set_error(
                message=self.env._("Unsupported activity type: %(kind)s.", kind=self.activity_type),
                check_participant_completed=False,
            )
        else:
            handler(runnable)

        participants.check_completed()

    def _spawn_child_traces(self, parent_traces, children=None) -> None:
        """Create downstream traces for processed parent traces."""
        self.ensure_one()
        child_acts = self.child_ids if children is None else children
        if not parent_traces or not child_acts:
            return
        now = fields.Datetime.now()
        calendar = self.campaign_id.scheduling_calendar_id
        trace_model = self.env["marketing.trace"]
        vals_batch: list[dict] = []
        immediate_acts: list[tuple[models.Model, int]] = []
        earliest_cron = None

        for p_trace in parent_traces:
            part = p_trace.participant_id
            existing_act_ids = set(part.trace_ids.mapped("activity_id").ids)
            for child in child_acts:
                if child.id in existing_act_ids:
                    continue
                trig_trace = False
                if child.triggering_activity_id:
                    if child.triggering_activity_id == self:
                        trig_trace = p_trace
                    else:
                        trig_act = child.triggering_activity_id
                        trig_trace = part.trace_ids.filtered(
                            lambda t, ta=trig_act: t.activity_id == ta
                        )[:1]
                processed_evts = trig_trace._processed_trigger_set() if trig_trace else set()
                neg_pos = NEGATIVE_TO_POSITIVE_TRIGGER.get(child.trigger_type)
                if neg_pos and neg_pos in processed_evts:
                    continue

                is_positive_mail_wait = (
                    child.activity_type != "split"
                    and child.trigger_type in MAIL_INTERACTION_TRIGGERS
                    and child.trigger_type not in NEGATIVE_TO_POSITIVE_TRIGGER
                )
                if is_positive_mail_wait:
                    if child.trigger_type in processed_evts:
                        due = plan_schedule_datetime(
                            now, child.interval_number, child.interval_type, calendar=calendar
                        )
                    else:
                        due = False
                else:
                    due = plan_schedule_datetime(
                        now, child.interval_number, child.interval_type, calendar=calendar
                    )

                vals_batch.append({
                    "participant_id": part.id,
                    "activity_id": child.id,
                    "parent_id": p_trace.id,
                    "triggering_trace_id": trig_trace.id if trig_trace else False,
                    "state": "scheduled",
                    "schedule_date": due,
                })
                if due and (earliest_cron is None or due < earliest_cron):
                    earliest_cron = due

        if vals_batch:
            created = trace_model.create(vals_batch)
            for tr in created:
                if (
                    tr.schedule_date
                    and tr.schedule_date <= now
                    and tr.activity_id.interval_number == 0
                ):
                    immediate_acts.append((tr.activity_id, tr.id))

        if earliest_cron and earliest_cron > now:
            cron = self.env.ref(
                "marketing_automation.ir_cron_campaign_execute_activities",
                raise_if_not_found=False,
            )
            if cron:
                cron.sudo()._trigger(earliest_cron)

    def _execute_structure(self, traces) -> None:
        traces.action_set_processed(check_participant_completed=False)
        self._spawn_child_traces(traces)

    def _dispatch_mailing_without_commit(self, mailing, res_ids: list[int]) -> None:
        """Send a campaign mailing via composer with auto_commit disabled for savepoint safety."""
        if not res_ids:
            raise UserError(self.env._("There are no recipients selected."))
        context_user = mailing.user_id or mailing.write_uid or self.env.user
        scoped = mailing.with_context(
            **self.env["res.users"].with_user(context_user).context_get()
        )
        root_partner = self.env.ref("base.partner_root")
        current_partner = self.env.user.partner_id
        author_partner = (
            scoped.user_id.partner_id if current_partner == root_partner else current_partner
        )
        mail_payload = {
            "subject": scoped.subject,
            "body": scoped._prepend_preview(scoped.body_html or "", scoped.preview),
            "email_from": scoped.email_from,
            "author_id": author_partner.id,
            "model": scoped.mailing_model_real,
            "composition_mode": "mass_mail",
            "force_send": False,
            "mass_mailing_id": scoped.id,
            "marketing_activity_id": self.id,
            "mail_server_id": scoped.mail_server_id.id,
            "template_id": False,
            "auto_delete": not scoped.keep_archives,
            "auto_delete_keep_log": scoped.reply_to_mode == "update",
            "reply_to_force_new": scoped.reply_to_mode == "new",
            "use_exclusion_list": scoped.use_exclusion_list,
            "attachment_ids": [(4, att.id) for att in scoped.attachment_ids],
            "mailing_list_ids": [(4, ml.id) for ml in scoped.contact_list_ids],
        }
        if scoped.reply_to_mode == "new":
            mail_payload["reply_to"] = scoped.reply_to
        composer = (
            scoped.env["mail.compose.message"]
            .with_context(
                active_ids=res_ids,
                default_composition_mode="mass_mail",
                **scoped._get_mass_mailing_context(),
            )
            .create(mail_payload)
        )
        composer._action_send_mail(auto_commit=False)
        scoped.write({
            "state": "done",
            "sent_date": fields.Datetime.now(),
            "kpi_mail_required": not scoped.sent_date,
        })

    def _execute_mail(self, traces) -> None:
        mailing = self.mass_mailing_id
        if not mailing:
            traces.action_set_error(
                message=self.env._("No email mailing is assigned to this step."),
                check_participant_completed=False,
            )
            return
        res_ids = list({t.res_id for t in traces})
        trace_map = {t.res_id: t.id for t in traces}
        try:
            with self.env.cr.savepoint():
                ctx_mailing = mailing.sudo().with_context(
                    marketing_activity_id=self.id,
                    default_marketing_activity_id=self.id,
                    marketing_trace_map=trace_map,
                )
                if ctx_mailing.mailing_model_id != self.model_id:
                    ctx_mailing.write({"mailing_model_id": self.model_id.id})
                if self.utm_campaign_id and ctx_mailing.campaign_id != self.utm_campaign_id:
                    ctx_mailing.write({"campaign_id": self.utm_campaign_id.id})
                self._dispatch_mailing_without_commit(ctx_mailing, res_ids)
        except Exception as exc:  # noqa: BLE001
            _logger.warning("Marketing email activity %s failed: %s", self.id, exc)
            traces.action_set_error(message=str(exc), check_participant_completed=False)
            return

        succeeded = self.env["marketing.trace"]
        for trace in traces:
            m_traces = trace.mailing_trace_ids
            if m_traces and all(mt.trace_status == "error" for mt in m_traces):
                reason = m_traces[0].failure_reason or m_traces[0].failure_type or self.env._(
                    "Email delivery error."
                )
                trace.action_set_error(message=str(reason), check_participant_completed=False)
            elif m_traces and all(mt.trace_status == "cancel" for mt in m_traces):
                reason = m_traces[0].failure_reason or m_traces[0].failure_type or self.env._(
                    "Email sending was canceled."
                )
                trace.action_set_canceled(message=str(reason), check_participant_completed=False)
            else:
                trace.action_set_processed(check_participant_completed=False)
                succeeded |= trace
        if succeeded:
            self._spawn_child_traces(succeeded)

    def _execute_action(self, traces) -> None:
        action = self.server_action_id
        if not action:
            traces.action_set_error(
                message=self.env._("No server action is assigned to this step."),
                check_participant_completed=False,
            )
            return
        succeeded = self.env["marketing.trace"]
        for trace in traces:
            try:
                with self.env.cr.savepoint():
                    action.with_context(
                        active_model=self.model_name,
                        active_id=trace.res_id,
                        active_ids=[trace.res_id],
                    ).run()
            except Exception as exc:  # noqa: BLE001
                _logger.warning(
                    "Server action %s failed on trace %s: %s", action.id, trace.id, exc
                )
                trace.action_set_error(message=str(exc), check_participant_completed=False)
            else:
                trace.action_set_processed(check_participant_completed=False)
                succeeded |= trace
        if succeeded:
            self._spawn_child_traces(succeeded)

    def _execute_log_note(self, traces) -> None:
        body_text = (self.log_note_body or "").strip()
        target_model = self.env[self.model_name].sudo()
        records = target_model.browse([t.res_id for t in traces]).exists()
        body_markup = Markup("<p>%s</p>") % escape(body_text)
        if records:
            records._message_log_batch(bodies={rec.id: body_markup for rec in records})
        traces.action_set_processed(check_participant_completed=False)
        self._spawn_child_traces(traces)

    def _resolve_record_email(self, record) -> tuple[str, str, int | False]:
        email = ""
        for fname in ("email_normalized", "email", "email_from"):
            if fname in record._fields and record[fname]:
                email = str(record[fname]).strip()
                break
        if not email and "partner_id" in record._fields and record.partner_id:
            email = str(
                record.partner_id.email_normalized or record.partner_id.email or ""
            ).strip()
        partner_id = record.id if record._name == "res.partner" else (
            record.partner_id.id
            if "partner_id" in record._fields and record.partner_id
            else False
        )
        return email, (record.display_name or email), partner_id

    def _execute_subscribe_to_list(self, traces) -> None:
        mlist = self.subscribe_to_list_id.sudo()
        if not mlist:
            traces.action_set_error(
                message=self.env._("No mailing list is assigned to this step."),
                check_participant_completed=False,
            )
            return
        mode = self.subscribe_to_list_action or "add"
        target_model = self.env[self.model_name].sudo()
        contact_model = self.env["mailing.contact"].sudo()
        sub_model = self.env["mailing.subscription"].sudo()
        succeeded = self.env["marketing.trace"]

        for trace in traces:
            rec = target_model.browse(trace.res_id)
            email, label, partner_id = self._resolve_record_email(rec)
            if not email:
                trace.action_set_canceled(
                    message=self.env._(
                        "Cannot update mailing list subscription without an email address."
                    ),
                    check_participant_completed=False,
                )
                continue
            if mode == "add":
                contact = contact_model.search(
                    [("email_normalized", "=", email.lower())], limit=1
                )
                if not contact:
                    contact = contact_model.search([("email", "=ilike", email)], limit=1)
                if not contact:
                    c_vals = {"name": label, "email": email}
                    if partner_id:
                        c_vals["partner_id"] = partner_id
                    contact = contact_model.create(c_vals)
                elif partner_id and not contact.partner_id:
                    contact.write({"partner_id": partner_id})
                sub = sub_model.search(
                    [("list_id", "=", mlist.id), ("contact_id", "=", contact.id)], limit=1
                )
                if sub:
                    if sub.opt_out:
                        sub.write({"opt_out": False})
                else:
                    sub_model.create({
                        "list_id": mlist.id,
                        "contact_id": contact.id,
                        "opt_out": False,
                    })
            else:
                contacts = contact_model.search([
                    "|",
                    ("email_normalized", "=", email.lower()),
                    ("email", "=ilike", email),
                ])
                if contacts:
                    subs = sub_model.search([
                        ("list_id", "=", mlist.id),
                        ("contact_id", "in", contacts.ids),
                    ])
                    if subs:
                        subs.write({"opt_out": True})
            trace.action_set_processed(check_participant_completed=False)
            succeeded |= trace

        if succeeded:
            self._spawn_child_traces(succeeded)

    def _execute_split(self, traces) -> None:
        yes_traces = self.env["marketing.trace"]
        no_traces = self.env["marketing.trace"]

        if self.triggering_activity_id and self.trigger_type in MAIL_INTERACTION_TRIGGERS:
            wanted = self.trigger_type
            for trace in traces:
                trig_tr = trace.participant_id.trace_ids.filtered(
                    lambda t: t.activity_id == self.triggering_activity_id
                )[:1]
                evts = trig_tr._processed_trigger_set() if trig_tr else set()
                if wanted in evts:
                    yes_traces |= trace
                else:
                    no_traces |= trace
        else:
            split_dom = parse_domain_expr(self.env, self.split_domain)
            res_ids = list({t.res_id for t in traces})
            if split_dom:
                matched_ids = set(
                    self.env[self.model_name]
                    .sudo()
                    .search([("id", "in", res_ids), *split_dom])
                    .ids
                )
            else:
                matched_ids = set(res_ids)
            yes_traces = traces.filtered(lambda t: t.res_id in matched_ids)
            no_traces = traces - yes_traces

        traces.action_set_processed(check_participant_completed=False)
        yes_children = self.child_ids.filtered(lambda c: not c.is_split_no)
        no_children = self.child_ids.filtered("is_split_no")
        if yes_traces and yes_children:
            self._spawn_child_traces(yes_traces, children=yes_children)
        if no_traces and no_children:
            self._spawn_child_traces(no_traces, children=no_children)

    # ------------------------------------------------------------------
    # Waiting-condition daily cron
    # ------------------------------------------------------------------

    @api.model
    def _cron_update_status(self, batch_size: int | None = None) -> int:
        limit = batch_size or (
            self.env["ir.config_parameter"]
            .sudo()
            .get_int("marketing.trace.batch.size", default=500)
        )
        waiting_groups = self.env["marketing.trace"]._read_group(
            domain=[
                ("state", "=", "waiting"),
                ("campaign_id.active", "=", True),
                ("campaign_id.state", "=", "running"),
                ("participant_id.state", "=", "running"),
            ],
            groupby=["activity_id"],
            aggregates=["__count"],
        )
        rescheduled = 0
        for act, _cnt in waiting_groups:
            rescheduled += act._update_waiting_traces(batch_size=limit)
        return rescheduled

    def _update_waiting_traces(self, batch_size: int = 500) -> int:
        self.ensure_one()
        waiting = self.env["marketing.trace"].search(
            [
                ("activity_id", "=", self.id),
                ("state", "=", "waiting"),
                ("participant_id.state", "=", "running"),
            ],
            limit=batch_size,
        )
        if not waiting:
            return 0
        wait_dom = parse_domain_expr(self.env, self.wait_value_domain)
        res_ids = list({t.res_id for t in waiting})
        matched_ids = set(
            self.env[self.model_name].sudo().search([("id", "in", res_ids), *wait_dom]).ids
        )
        ready = waiting.filtered(lambda t: t.res_id in matched_ids)
        if not ready:
            return 0
        now = fields.Datetime.now()
        due = plan_schedule_datetime(
            now,
            self.interval_number,
            self.interval_type,
            calendar=self.campaign_id.scheduling_calendar_id,
        )
        ready.action_set_scheduled(schedule_date=due)
        cron = self.env.ref(
            "marketing_automation.ir_cron_campaign_execute_activities",
            raise_if_not_found=False,
        )
        if cron:
            cron.sudo()._trigger(due)
        return len(ready)

    # ------------------------------------------------------------------
    # Email node stat drill-down actions
    # ------------------------------------------------------------------

    def _action_view_participants_by_trace_domain(self, title: str, trace_domain: list) -> dict:
        self.ensure_one()
        part_ids = (
            self.env["marketing.trace"]
            .search([
                ("activity_id", "=", self.id),
                ("is_test", "=", False),
                *trace_domain,
            ])
            .mapped("participant_id")
            .ids
        )
        return {
            "type": "ir.actions.act_window",
            "name": title,
            "res_model": "marketing.participant",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("id", "in", part_ids)],
            "context": {"create": False, "search_default_campaign_id": self.campaign_id.id},
        }

    def action_view_sent(self) -> dict:
        return self._action_view_participants_by_trace_domain(
            self.env._("Sent Participants"),
            [("mailing_trace_ids.trace_status", "in", ("sent", "open", "reply", "bounce"))],
        )

    def action_view_opened(self) -> dict:
        return self._action_view_participants_by_trace_domain(
            self.env._("Opened Participants"),
            [("mailing_trace_ids.trace_status", "in", ("open", "reply"))],
        )

    def action_view_clicked(self) -> dict:
        return self._action_view_participants_by_trace_domain(
            self.env._("Clicked Participants"),
            [("mailing_trace_ids.links_click_datetime", "!=", False)],
        )

    def action_start_designing_mailing(self) -> dict:
        """Create and bind a campaign-scoped mailing, returning the streamlined editor action."""
        self.ensure_one()
        mailing = self.env["mailing.mailing"].create({
            "subject": self.name or self.env._("New Email"),
            "campaign_id": self.utm_campaign_id.id,
            "mailing_model_id": self.model_id.id,
            "mailing_type": "mail",
            "use_in_marketing_automation": True,
            "state": "draft",
        })
        self.write({"mass_mailing_id": mailing.id})
        view = self.env.ref("marketing_automation.mailing_mailing_view_form_mkauto")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Marketing Automation Mailing"),
            "res_model": "mailing.mailing",
            "res_id": mailing.id,
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "current",
            "context": {
                "default_campaign_id": self.utm_campaign_id.id,
                "default_mailing_model_id": self.model_id.id,
                "default_mailing_type": "mail",
                "default_use_in_marketing_automation": True,
            },
        }

    def action_view_replied(self) -> dict:
        return self._action_view_participants_by_trace_domain(
            self.env._("Replied Participants"),
            [("mailing_trace_ids.trace_status", "=", "reply")],
        )
