# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models

from .domain_guard import (
    IMPLIED_TRIGGER_MAP,
    OPPOSITE_CANCEL_MAP,
    plan_schedule_datetime,
)


class MarketingTrace(models.Model):
    _name = "marketing.trace"
    _description = "Marketing Trace"
    _order = "schedule_date desc, id asc"
    _rec_name = "participant_id"

    participant_id = fields.Many2one(
        comodel_name="marketing.participant",
        string="Participant",
        required=True,
        ondelete="cascade",
        index=True,
    )
    res_id = fields.Integer(
        string="Record ID",
        related="participant_id.res_id",
        store=True,
        readonly=True,
        index=True,
    )
    is_test = fields.Boolean(
        string="Test Trace",
        related="participant_id.is_test",
        store=True,
        readonly=True,
        index=True,
    )
    activity_id = fields.Many2one(
        comodel_name="marketing.activity",
        string="Activity",
        required=True,
        ondelete="cascade",
        index=True,
    )
    activity_type = fields.Selection(
        related="activity_id.activity_type",
        readonly=True,
    )
    trigger_type = fields.Selection(
        related="activity_id.trigger_type",
        readonly=True,
    )
    campaign_id = fields.Many2one(
        comodel_name="marketing.campaign",
        related="activity_id.campaign_id",
        readonly=True,
    )
    trigger_category = fields.Selection(
        related="activity_id.trigger_category",
        readonly=True,
    )
    parent_id = fields.Many2one(
        comodel_name="marketing.trace",
        string="Parent Trace",
        ondelete="cascade",
        index=True,
    )
    child_ids = fields.One2many(
        comodel_name="marketing.trace",
        inverse_name="parent_id",
        string="Child Traces",
    )
    triggering_trace_id = fields.Many2one(
        comodel_name="marketing.trace",
        string="Triggering Trace",
        ondelete="set null",
        index=True,
    )
    triggered_trace_ids = fields.One2many(
        comodel_name="marketing.trace",
        inverse_name="triggering_trace_id",
        string="Triggered Traces",
    )
    triggered_activity_ids = fields.One2many(
        related="activity_id.triggered_activity_ids",
        readonly=True,
    )
    processed_triggers = fields.Char(string="Processed Triggers", default="")
    state = fields.Selection(
        selection=[
            ("scheduled", "Scheduled"),
            ("waiting", "Waiting"),
            ("processed", "Processed"),
            ("rejected", "Rejected"),
            ("canceled", "Cancelled"),
            ("error", "Error"),
        ],
        string="State",
        default="scheduled",
        required=True,
        index=True,
    )
    schedule_date = fields.Datetime(string="Schedule Date")
    state_msg = fields.Char(string="State Message")
    mailing_trace_ids = fields.One2many(
        comodel_name="mailing.trace",
        inverse_name="marketing_trace_id",
        string="Mass Mailing Statistics",
    )
    mailing_trace_status = fields.Selection(
        related="mailing_trace_ids.trace_status",
        string="Mailing Status",
        readonly=True,
    )
    links_click_datetime = fields.Datetime(
        string="Clicked On",
        compute="_compute_links_click_datetime",
    )

    @api.depends("mailing_trace_ids.links_click_datetime")
    def _compute_links_click_datetime(self) -> None:
        for trace in self:
            clicks = [
                mt.links_click_datetime
                for mt in trace.mailing_trace_ids
                if mt.links_click_datetime
            ]
            trace.links_click_datetime = max(clicks) if clicks else False

    def _processed_trigger_set(self) -> set[str]:
        self.ensure_one()
        if not self.processed_triggers:
            return set()
        return {tok.strip() for tok in self.processed_triggers.split(",") if tok.strip()}

    def action_execute(self) -> bool:
        """Immediately execute selected traces regardless of their future schedule date."""
        for activity, batch in self.grouped("activity_id").items():
            runnable = batch.filtered(lambda t: t.state in ("scheduled", "waiting"))
            if runnable:
                activity.with_context(mkauto_manual_execute=True).execute_on_traces(runnable)
        return True

    def action_set_canceled(
        self,
        message: str | None = None,
        check_participant_completed: bool = False,
    ) -> bool:
        vals: dict = {"state": "canceled"}
        if message is not None:
            vals["state_msg"] = message
        self.write(vals)
        if check_participant_completed:
            self.mapped("participant_id").check_completed()
        return True

    def action_set_canceled_manual(self) -> bool:
        return self.action_set_canceled(
            message=self.env._("Canceled manually by user."),
            check_participant_completed=True,
        )

    def action_set_error(
        self,
        message: str | None = None,
        check_participant_completed: bool = False,
    ) -> bool:
        vals: dict = {"state": "error"}
        if message is not None:
            vals["state_msg"] = message
        self.write(vals)
        if check_participant_completed:
            self.mapped("participant_id").check_completed()
        return True

    def action_set_processed(self, check_participant_completed: bool = False) -> bool:
        now = fields.Datetime.now()
        for trace in self:
            trace.write({
                "state": "processed",
                "schedule_date": now,
                "state_msg": False,
            })
        if check_participant_completed:
            self.mapped("participant_id").check_completed()
        return True

    def action_set_rejected(
        self,
        message: str | None = None,
        check_participant_completed: bool = False,
    ) -> bool:
        vals: dict = {"state": "rejected"}
        if message is not None:
            vals["state_msg"] = message
        self.write(vals)
        if check_participant_completed:
            self.mapped("participant_id").check_completed()
        return True

    def action_set_scheduled(self, schedule_date=None) -> bool:
        vals: dict = {"state": "scheduled", "state_msg": False}
        if schedule_date is not None:
            vals["schedule_date"] = schedule_date
        self.write(vals)
        return True

    def action_set_waiting(self) -> bool:
        self.write({"state": "waiting", "state_msg": False})
        return True

    def _update_schedule_date(self) -> None:
        """Recompute scheduled timestamp from parent timestamp and updated activity delay."""
        now = fields.Datetime.now()
        for trace in self.filtered(lambda t: t.state == "scheduled" and t.schedule_date):
            act = trace.activity_id
            anchor = trace.parent_id.schedule_date if trace.parent_id else now
            if not anchor:
                anchor = now
            new_dt = plan_schedule_datetime(
                anchor,
                act.interval_number,
                act.interval_type,
                calendar=act.campaign_id.scheduling_calendar_id,
            )
            trace.write({"schedule_date": new_dt})

    def _collect_descendants(self) -> models.Model:
        """Gather all transitive descendant traces without including self."""
        visited: set[int] = set(self.ids)
        frontier = self.mapped("child_ids") | self.mapped("triggered_trace_ids")
        collected = self.env["marketing.trace"]
        while frontier:
            fresh = frontier.filtered(lambda t: t.id not in visited)
            if not fresh:
                break
            visited.update(fresh.ids)
            collected |= fresh
            frontier = fresh.mapped("child_ids") | fresh.mapped("triggered_trace_ids")
        return collected

    def _cancel_with_open_descendants(self, message: str | None = None) -> None:
        """Cancel self and all open (scheduled or waiting) descendant traces."""
        reason = message or self.env._("Canceled because an upstream branch terminated.")
        targets = (self | self._collect_descendants()).filtered(
            lambda t: t.state in ("scheduled", "waiting")
        )
        if targets:
            targets.action_set_canceled(message=reason, check_participant_completed=False)
        self.mapped("participant_id").check_completed()

    def process_event(self, trigger_type: str) -> None:
        """React to an email interaction callback on active campaign traces."""
        if trigger_type not in IMPLIED_TRIGGER_MAP:
            return
        eligible = self.filtered(
            lambda t: t.campaign_id.state in ("draft", "running")
            and t.participant_id.state in ("running", "completed")
        )
        if not eligible:
            return

        now = fields.Datetime.now()
        implied = IMPLIED_TRIGGER_MAP[trigger_type]
        cancel_types = set(OPPOSITE_CANCEL_MAP.get(trigger_type, ()))
        immediate_traces = self.env["marketing.trace"]
        earliest_cron_dt = None

        for trace in eligible:
            existing_tokens = trace._processed_trigger_set()
            ordered_tokens = [
                tok
                for tok in (trace.processed_triggers or "").split(",")
                if tok.strip()
            ]
            for tok in implied:
                if tok not in existing_tokens:
                    ordered_tokens.append(tok)
                    existing_tokens.add(tok)
            trace.write({"processed_triggers": ",".join(ordered_tokens)})

            downstream = trace.child_ids | trace.triggered_trace_ids
            if cancel_types:
                to_cancel = downstream.filtered(
                    lambda c: c.state in ("scheduled", "waiting")
                    and c.trigger_type in cancel_types
                )
                if to_cancel:
                    to_cancel.action_set_canceled(
                        message=self.env._(
                            "Canceled after email event '%(evt)s' occurred.",
                            evt=trigger_type,
                        ),
                        check_participant_completed=False,
                    )

            matching_existing = downstream.filtered(
                lambda c: c.state in ("scheduled", "waiting")
                and c.trigger_type in implied
                and not c.schedule_date
            )
            for child_trace in matching_existing:
                act = child_trace.activity_id
                if act.interval_number <= 0:
                    child_trace.write({"state": "scheduled", "schedule_date": now})
                    immediate_traces |= child_trace
                else:
                    due = plan_schedule_datetime(
                        now,
                        act.interval_number,
                        act.interval_type,
                        calendar=trace.campaign_id.scheduling_calendar_id,
                    )
                    child_trace.write({"state": "scheduled", "schedule_date": due})
                    if earliest_cron_dt is None or due < earliest_cron_dt:
                        earliest_cron_dt = due
                if trace.participant_id.state == "completed":
                    trace.participant_id.action_set_running()

            if trigger_type == "mail_reply":
                reply_immediate, reply_due = trace._trigger_global_reply_path(now)
                immediate_traces |= reply_immediate
                if reply_due and (earliest_cron_dt is None or reply_due < earliest_cron_dt):
                    earliest_cron_dt = reply_due

        if immediate_traces:
            for act, batch in immediate_traces.grouped("activity_id").items():
                act.execute_on_traces(batch)

        if earliest_cron_dt:
            cron = self.env.ref(
                "marketing_automation.ir_cron_campaign_execute_activities",
                raise_if_not_found=False,
            )
            if cron:
                cron.sudo()._trigger(earliest_cron_dt)

        eligible.mapped("participant_id").check_completed()

    def _trigger_global_reply_path(self, now):
        """Enroll participant onto root Global Reply Path steps once per participant."""
        self.ensure_one()
        campaign = self.campaign_id
        reply_roots = campaign.marketing_activity_ids.filtered(
            lambda a: not a.parent_id and a.trigger_type == "collect_reply"
        )
        immediate = self.env["marketing.trace"]
        earliest = None
        if not reply_roots:
            return immediate, earliest

        if campaign.collect_reply_early_end:
            open_desc = self._collect_descendants().filtered(
                lambda t: t.state in ("scheduled", "waiting")
                and t.activity_id not in reply_roots
            )
            if open_desc:
                open_desc.action_set_canceled(
                    message=self.env._("Canceled because participant replied to an email."),
                    check_participant_completed=False,
                )

        existing_act_ids = set(self.participant_id.trace_ids.mapped("activity_id").ids)
        for root_act in reply_roots:
            if root_act.id in existing_act_ids:
                continue
            due = plan_schedule_datetime(
                now,
                root_act.interval_number,
                root_act.interval_type,
                calendar=campaign.scheduling_calendar_id,
            )
            new_trace = self.env["marketing.trace"].create({
                "participant_id": self.participant_id.id,
                "activity_id": root_act.id,
                "triggering_trace_id": self.id,
                "state": "scheduled",
                "schedule_date": due,
            })
            if self.participant_id.state == "completed":
                self.participant_id.action_set_running()
            if root_act.interval_number <= 0:
                immediate |= new_trace
            elif earliest is None or due < earliest:
                earliest = due
        return immediate, earliest
