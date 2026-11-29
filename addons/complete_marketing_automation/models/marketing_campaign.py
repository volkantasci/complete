# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class CompleteMarketingCampaign(models.Model):
    _name = "complete.marketing.campaign"
    _description = "Automated Marketing Campaign"
    _inherit = ["mail.thread"]
    _order = "id desc"

    name = fields.Char(required=True, tracking=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    owner_id = fields.Many2one(
        comodel_name="res.users",
        string="Campaign Owner",
        default=lambda self: self.env.user,
    )
    model_id = fields.Many2one(
        comodel_name="ir.model",
        string="Target Model",
        required=True,
        ondelete="cascade",
        domain=[("transient", "=", False)],
    )
    model_name = fields.Char(related="model_id.model", store=True, readonly=True)
    audience_domain = fields.Char(
        string="Audience Filter Domain",
        default="[]",
        help="Odoo domain expression evaluated against Target Model to enroll participants.",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("running", "Running"),
            ("stopped", "Stopped"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    step_ids = fields.One2many(
        comodel_name="complete.marketing.step",
        inverse_name="campaign_id",
        string="Workflow Steps",
    )
    participant_ids = fields.One2many(
        comodel_name="complete.marketing.participant",
        inverse_name="campaign_id",
        string="Enrolled Participants",
    )
    enrolled_count = fields.Integer(compute="_compute_metrics", store=True)
    completed_count = fields.Integer(compute="_compute_metrics", store=True)

    @api.depends("participant_ids.state")
    def _compute_metrics(self):
        for camp in self:
            camp.enrolled_count = len(camp.participant_ids)
            camp.completed_count = len(
                camp.participant_ids.filtered(lambda p: p.state == "completed")
            )

    def _parse_domain(self) -> list:
        self.ensure_one()
        raw = (self.audience_domain or "[]").strip()
        try:
            dom = ast.literal_eval(raw)
        except Exception as exc:
            raise ValidationError(
                self.env._("Invalid audience domain '%(dom)s': %(err)s", dom=raw, err=exc)
            ) from exc
        if not isinstance(dom, list):
            raise ValidationError(self.env._("Audience domain must evaluate to a list."))
        return dom

    def action_start(self):
        for camp in self:
            if not camp.step_ids:
                raise UserError(self.env._("Add at least one workflow step before starting."))
            camp._parse_domain()
            camp.write({"state": "running"})
            camp.action_sync_participants()
        return True

    def action_stop(self):
        self.write({"state": "stopped"})
        return True

    def action_reset_draft(self):
        self.write({"state": "draft"})
        return True

    def action_sync_participants(self):
        """Enroll newly matching records from Target Model into running campaigns."""
        total_enrolled = 0
        Participant = self.env["complete.marketing.participant"]
        for camp in self.filtered(lambda c: c.state == "running"):
            target_model = self.env[camp.model_name]
            records = target_model.search(camp._parse_domain())
            existing_ids = set(camp.participant_ids.mapped("res_id"))
            new_vals = [
                {
                    "campaign_id": camp.id,
                    "res_id": rec.id,
                    "record_label": rec.display_name,
                }
                for rec in records
                if rec.id not in existing_ids
            ]
            if new_vals:
                created = Participant.create(new_vals)
                total_enrolled += len(created)
                created._schedule_initial_steps()
        return total_enrolled

    def action_execute_due_steps(self, reference_dt=None):
        """Execute all due scheduled traces across selected running campaigns."""
        now = reference_dt or fields.Datetime.now()
        due_traces = self.env["complete.marketing.trace"].search(
            [
                ("campaign_id", "in", self.filtered(lambda c: c.state == "running").ids),
                ("state", "=", "scheduled"),
                ("scheduled_at", "<=", now),
            ],
            order="scheduled_at asc, id asc",
        )
        executed = 0
        for trace in due_traces:
            if trace.action_execute():
                executed += 1
        return executed


class CompleteMarketingStep(models.Model):
    _name = "complete.marketing.step"
    _description = "Marketing Campaign Workflow Step"
    _order = "sequence, id"

    campaign_id = fields.Many2one(
        comodel_name="complete.marketing.campaign",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    action_type = fields.Selection(
        selection=[
            ("chatter_note", "Post Internal Note"),
            ("mail_message", "Send Notification Message"),
            ("schedule_activity", "Schedule Follow-Up Activity"),
        ],
        default="chatter_note",
        required=True,
    )
    delay_value = fields.Integer(string="Delay", default=0)
    delay_unit = fields.Selection(
        selection=[
            ("hours", "Hour(s)"),
            ("days", "Day(s)"),
            ("weeks", "Week(s)"),
        ],
        default="days",
        required=True,
    )
    message_subject = fields.Char(string="Subject")
    message_body = fields.Text(string="Message / Instructions", required=True)
    activity_user_id = fields.Many2one(comodel_name="res.users", string="Activity Assignee")

    def _compute_scheduled_dt(self, base_dt):
        self.ensure_one()
        val = max(0, int(self.delay_value))
        if self.delay_unit == "hours":
            return base_dt + timedelta(hours=val)
        if self.delay_unit == "weeks":
            return base_dt + timedelta(weeks=val)
        return base_dt + timedelta(days=val)


class CompleteMarketingParticipant(models.Model):
    _name = "complete.marketing.participant"
    _description = "Marketing Campaign Participant"
    _order = "id desc"

    campaign_id = fields.Many2one(
        comodel_name="complete.marketing.campaign",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="campaign_id.company_id", store=True, readonly=True)
    model_name = fields.Char(related="campaign_id.model_name", store=True, readonly=True)
    res_id = fields.Integer(string="Record ID", required=True, index=True)
    record_label = fields.Char(string="Target Record")
    enrolled_at = fields.Datetime(default=fields.Datetime.now, readonly=True)
    state = fields.Selection(
        selection=[
            ("active", "Active"),
            ("completed", "Completed"),
            ("unsubscribed", "Opted Out"),
        ],
        default="active",
        required=True,
    )
    trace_ids = fields.One2many(
        comodel_name="complete.marketing.trace",
        inverse_name="participant_id",
        string="Step Executions",
    )

    def _schedule_initial_steps(self):
        Trace = self.env["complete.marketing.trace"]
        now = fields.Datetime.now()
        vals_list = []
        for part in self:
            for step in part.campaign_id.step_ids.sorted(key=lambda s: (s.sequence, s.id)):
                vals_list.append(
                    {
                        "participant_id": part.id,
                        "step_id": step.id,
                        "scheduled_at": step._compute_scheduled_dt(now),
                    }
                )
        if vals_list:
            Trace.create(vals_list)

    def action_opt_out(self):
        self.write({"state": "unsubscribed"})
        self.trace_ids.filtered(lambda t: t.state == "scheduled").write({"state": "cancelled"})
        return True


class CompleteMarketingTrace(models.Model):
    _name = "complete.marketing.trace"
    _description = "Marketing Automation Execution Trace"
    _order = "scheduled_at asc, id asc"

    participant_id = fields.Many2one(
        comodel_name="complete.marketing.participant",
        required=True,
        ondelete="cascade",
        index=True,
    )
    campaign_id = fields.Many2one(related="participant_id.campaign_id", store=True, readonly=True)
    step_id = fields.Many2one(
        comodel_name="complete.marketing.step",
        required=True,
        ondelete="cascade",
    )
    scheduled_at = fields.Datetime(required=True, index=True)
    executed_at = fields.Datetime(readonly=True)
    state = fields.Selection(
        selection=[
            ("scheduled", "Scheduled"),
            ("processed", "Executed"),
            ("cancelled", "Cancelled"),
            ("error", "Error"),
        ],
        default="scheduled",
        required=True,
    )
    error_message = fields.Char(readonly=True)

    def action_execute(self) -> bool:
        self.ensure_one()
        if self.state != "scheduled" or self.participant_id.state != "active":
            return False
        model_name = self.participant_id.model_name
        record = self.env[model_name].browse(self.participant_id.res_id).exists()
        if not record:
            self.write({"state": "cancelled", "error_message": "Target record no longer exists"})
            return False
        step = self.step_id
        try:
            if step.action_type in ("chatter_note", "mail_message") and hasattr(
                record, "message_post"
            ):
                subtype = (
                    "mail.mt_note" if step.action_type == "chatter_note" else "mail.mt_comment"
                )
                record.message_post(
                    subject=step.message_subject or step.name,
                    body=step.message_body,
                    subtype_xmlid=subtype,
                )
            elif step.action_type == "schedule_activity" and hasattr(record, "activity_schedule"):
                assignee = step.activity_user_id or self.campaign_id.owner_id or self.env.user
                record.activity_schedule(
                    summary=step.message_subject or step.name,
                    note=step.message_body,
                    user_id=assignee.id,
                )
            self.write({"state": "processed", "executed_at": fields.Datetime.now()})
            remaining = self.participant_id.trace_ids.filtered(lambda t: t.state == "scheduled")
            if not remaining:
                self.participant_id.write({"state": "completed"})
            return True
        except Exception as exc:
            self.write({"state": "error", "error_message": str(exc)[:250]})
            return False
