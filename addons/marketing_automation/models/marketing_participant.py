# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo import api, fields, models


class MarketingParticipant(models.Model):
    _name = "marketing.participant"
    _description = "Marketing Participant"
    _order = "id asc"
    _rec_name = "resource_ref"

    @api.model
    def _selection_target_model(self) -> list[tuple[str, str]]:
        target_models = self.env["ir.model"].sudo().search([
            ("is_mail_thread", "=", True),
            ("model", "!=", "mail.blacklist"),
        ])
        return [(rec.model, rec.name) for rec in target_models]

    campaign_id = fields.Many2one(
        comodel_name="marketing.campaign",
        string="Campaign",
        required=True,
        ondelete="cascade",
        index=True,
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        related="campaign_id.model_id",
        store=True,
        readonly=True,
        index=True,
    )
    model_name = fields.Char(
        string="Model Name",
        related="campaign_id.model_id.model",
        store=True,
        readonly=True,
    )
    res_id = fields.Integer(string="Record ID", index=True)
    resource_ref = fields.Reference(
        string="Participant Name",
        selection="_selection_target_model",
        compute="_compute_resource_ref",
        inverse="_inverse_resource_ref",
        search="_search_resource_ref",
    )
    trace_ids = fields.One2many(
        comodel_name="marketing.trace",
        inverse_name="participant_id",
        string="Traces",
    )
    state = fields.Selection(
        selection=[
            ("running", "Running"),
            ("completed", "Completed"),
            ("unlinked", "Unlinked"),
            ("rejected", "Rejected"),
            ("canceled", "Canceled"),
        ],
        string="State",
        default="running",
        required=True,
        index=True,
    )
    is_test = fields.Boolean(string="Test Record", default=False)
    anniversary_dt = fields.Datetime(string="Anniversary Enrollment Date")

    @api.model
    def default_get(self, fields_list: list[str]) -> dict:
        defaults = super().default_get(fields_list)
        if "res_id" in fields_list and not defaults.get("res_id"):
            model_name = self.env.context.get("default_model_name")
            if not model_name and defaults.get("campaign_id"):
                camp = self.env["marketing.campaign"].browse(defaults["campaign_id"])
                model_name = camp.model_name
            if model_name and model_name in self.env:
                sample = self.env[model_name].search([], limit=1)
                if sample:
                    defaults["res_id"] = sample.id
        return defaults

    @api.depends("model_name", "res_id")
    def _compute_resource_ref(self) -> None:
        for participant in self:
            if participant.model_name and participant.model_name in self.env:
                rec = self.env[participant.model_name].browse(participant.res_id or 0)
                if rec.exists():
                    participant.resource_ref = f"{participant.model_name},{rec.id}"
                else:
                    participant.resource_ref = False
            else:
                participant.resource_ref = False

    def _inverse_resource_ref(self) -> None:
        for participant in self:
            if participant.resource_ref:
                participant.res_id = participant.resource_ref.id

    @api.model
    def _search_resource_ref(self, operator: str, value) -> list:
        if not value:
            return [("res_id", "=" if operator == "=" else "!=", 0)]
        term = str(value)
        if "," in term and operator in ("=", "!="):
            m_name, raw_id = term.split(",", 1)
            if raw_id.isdigit():
                dom = ["&", ("model_name", "=", m_name), ("res_id", "=", int(raw_id))]
                return dom if operator == "=" else ["!", *dom]
        matched_ids: list[int] = []
        grouped = self._read_group([], groupby=["model_name"], aggregates=["id:array_agg"])
        for m_name, pids in grouped:
            if not m_name or m_name not in self.env:
                continue
            recs = self.env[m_name].name_search(term, operator="ilike", limit=200)
            target_ids = {row[0] for row in recs}
            if target_ids:
                hits = self.search([("id", "in", pids), ("res_id", "in", list(target_ids))])
                matched_ids.extend(hits.ids)
        if operator in ("!=", "not ilike", "not like"):
            return [("id", "not in", matched_ids)]
        return [("id", "in", matched_ids)]

    @api.depends("resource_ref", "model_name", "res_id")
    def _compute_display_name(self) -> None:
        for participant in self:
            ref = participant.resource_ref
            if ref:
                participant.display_name = ref.display_name
            elif participant.model_name and participant.res_id:
                participant.display_name = self.env._(
                    "Deleted record #%(rid)s", rid=participant.res_id
                )
            else:
                participant.display_name = self.env._("Participant #%(pid)s", pid=participant.id)

    def _cancel_open_traces(self, message: str) -> None:
        open_traces = self.mapped("trace_ids").filtered(
            lambda t: t.state in ("scheduled", "waiting")
        )
        if open_traces:
            open_traces.action_set_canceled(message=message, check_participant_completed=False)

    def check_completed(self) -> None:
        """Promote running participants to completed once no scheduled/waiting traces remain."""
        running = self.filtered(lambda p: p.state == "running")
        if not running:
            return
        open_groups = self.env["marketing.trace"]._read_group(
            domain=[
                ("participant_id", "in", running.ids),
                ("state", "in", ("scheduled", "waiting")),
            ],
            groupby=["participant_id"],
            aggregates=["__count"],
        )
        still_open = {row[0].id for row in open_groups}
        finished = running.filtered(lambda p: p.id not in still_open)
        if finished:
            finished.write({"state": "completed"})

    def action_set_completed(self, trace_message: str | None = None) -> bool:
        msg = trace_message or self.env._("Participant marked as completed.")
        self._cancel_open_traces(msg)
        self.write({"state": "completed"})
        return True

    def action_set_completed_manual(self) -> bool:
        return self.action_set_completed(
            trace_message=self.env._("Stopped manually by user.")
        )

    def action_set_running(self) -> bool:
        self.write({"state": "running"})
        return True

    def action_set_canceled(self, trace_message: str | None = None) -> bool:
        msg = trace_message or self.env._("Participant enrollment was canceled.")
        self._cancel_open_traces(msg)
        self.write({"state": "canceled"})
        return True

    def action_set_rejected(self, trace_message: str | None = None) -> bool:
        msg = trace_message or self.env._("Record no longer satisfies the enrollment criteria.")
        self._cancel_open_traces(msg)
        self.write({"state": "rejected"})
        return True

    def action_set_unlinked(self, trace_message: str | None = None) -> bool:
        msg = trace_message or self.env._("Underlying target record was removed.")
        self._cancel_open_traces(msg)
        self.write({"state": "unlinked"})
        return True

    def get_trace_flow_payload(self) -> dict:
        """Return serialized campaign flow structure overlaid with this participant's traces."""
        self.ensure_one()
        campaign = self.campaign_id
        activities_data = []
        sorted_acts = campaign.marketing_activity_ids.sorted(
            key=lambda a: (a.interval_standardized, a.id)
        )
        for act in sorted_acts:
            activities_data.append({
                "id": act.id,
                "name": act.name or "",
                "description": str(act.description or ""),
                "activity_type": act.activity_type,
                "server_action_state": act.server_action_state or False,
                "parent_id": act.parent_id.id or False,
                "is_split_no": bool(act.is_split_no),
                "trigger_type": act.trigger_type,
                "triggering_activity_id": act.triggering_activity_id.id or False,
                "triggering_activity_name": (
                    act.triggering_activity_id.mass_mailing_id.subject
                    or act.triggering_activity_id.name
                    or ""
                ),
                "mass_mailing_subject": act.mass_mailing_id.subject or "",
                "interval_number": act.interval_number,
                "interval_type": act.interval_type,
                "validity_duration": bool(act.validity_duration),
                "validity_duration_number": act.validity_duration_number,
                "validity_duration_type": act.validity_duration_type,
                "split_domain": act.split_domain or "",
                "wait_value_domain": act.wait_value_domain or "",
                "view_coordinates": act.view_coordinates or {},
            })
        traces_data = []
        for tr in self.trace_ids.sorted(key=lambda t: t.id):
            traces_data.append({
                "id": tr.id,
                "activity_id": tr.activity_id.id,
                "parent_id": tr.parent_id.id or False,
                "state": tr.state,
                "schedule_date": (
                    fields.Datetime.to_string(tr.schedule_date) if tr.schedule_date else False
                ),
                "state_msg": tr.state_msg or "",
                "trigger_type": tr.trigger_type,
                "processed_triggers": tr.processed_triggers or "",
                "mailing_trace_status": tr.mailing_trace_status or False,
            })
        return {
            "participant": {
                "id": self.id,
                "state": self.state,
                "is_test": bool(self.is_test),
                "create_date": (
                    fields.Datetime.to_string(self.create_date) if self.create_date else False
                ),
                "display_name": self.display_name,
            },
            "campaign": {
                "id": campaign.id,
                "name": campaign.name or "",
                "state": campaign.state,
                "model_label": campaign.model_id.name or "",
                "enroll_type": campaign.enroll_type,
                "enroll_type_label": dict(
                    campaign._fields["enroll_type"].selection
                ).get(campaign.enroll_type, campaign.enroll_type),
                "collect_reply_early_end": bool(campaign.collect_reply_early_end),
                "view_coordinates": campaign.view_coordinates or {},
            },
            "activities": activities_data,
            "traces": traces_data,
        }
