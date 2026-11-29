# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class CompleteApprovalRequest(models.Model):
    _name = "complete.approval.request"
    _description = "Approval Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _rec_name = "display_label"

    reference = fields.Char(
        string="Number",
        required=True,
        readonly=True,
        copy=False,
        default="/",
    )
    title = fields.Char(string="Subject", required=True, tracking=True)
    display_label = fields.Char(compute="_compute_display_label", store=True)
    type_id = fields.Many2one(
        comodel_name="complete.approval.type",
        string="Approval Type",
        required=True,
        tracking=True,
    )
    requester_id = fields.Many2one(
        comodel_name="res.users",
        string="Requested By",
        default=lambda self: self.env.user,
        required=True,
        tracking=True,
    )
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Employee",
        compute="_compute_employee_id",
        store=True,
        readonly=False,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="company_id.currency_id",
        readonly=True,
    )
    decision_state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("submitted", "Pending Approval"),
            ("approved", "Approved"),
            ("refused", "Refused"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    amount = fields.Monetary(currency_field="currency_id", tracking=True)
    date_start = fields.Date(string="Start Date")
    date_end = fields.Date(string="End Date")
    partner_id = fields.Many2one(comodel_name="res.partner", string="Counterparty")
    external_ref = fields.Char(string="External Reference")
    justification = fields.Html(string="Details")

    amount_policy = fields.Selection(related="type_id.amount_policy")
    period_policy = fields.Selection(related="type_id.period_policy")
    partner_policy = fields.Selection(related="type_id.partner_policy")
    reference_policy = fields.Selection(related="type_id.reference_policy")

    reviewer_ids = fields.One2many(
        comodel_name="complete.approval.reviewer",
        inverse_name="request_id",
        string="Reviewers",
    )
    approved_count = fields.Integer(compute="_compute_reviewer_stats")
    can_current_user_decide = fields.Boolean(compute="_compute_reviewer_stats")

    @api.depends("reference", "title")
    def _compute_display_label(self):
        for rec in self:
            if rec.reference and rec.reference != "/":
                rec.display_label = f"[{rec.reference}] {rec.title}"
            else:
                rec.display_label = rec.title

    @api.depends("requester_id", "company_id")
    def _compute_employee_id(self):
        for rec in self:
            emp = self.env["hr.employee"].search(
                [("user_id", "=", rec.requester_id.id), ("company_id", "=", rec.company_id.id)],
                limit=1,
            )
            rec.employee_id = emp

    @api.depends("reviewer_ids.vote", "reviewer_ids.user_id", "decision_state")
    def _compute_reviewer_stats(self):
        uid = self.env.uid
        for rec in self:
            rec.approved_count = len(rec.reviewer_ids.filtered(lambda r: r.vote == "approved"))
            rec.can_current_user_decide = rec.decision_state == "submitted" and bool(
                rec.reviewer_ids.filtered(lambda r: r.user_id.id == uid and r.vote == "pending")
            )

    @api.onchange("type_id", "employee_id")
    def _onchange_type_id_reviewers(self):
        for rec in self:
            if rec.decision_state != "draft" or not rec.type_id:
                continue
            rec.reviewer_ids = rec._prepare_default_reviewer_commands()

    def _prepare_default_reviewer_commands(self):
        self.ensure_one()
        commands = [Command.clear()]
        seen_users = set()
        seq = 10
        if (
            self.type_id.include_manager
            and self.employee_id.parent_id.user_id
            and self.employee_id.parent_id.user_id != self.requester_id
        ):
            mgr_user = self.employee_id.parent_id.user_id
            seen_users.add(mgr_user.id)
            commands.append(
                Command.create(
                    {
                        "sequence": seq,
                        "user_id": mgr_user.id,
                        "mandatory": True,
                        "vote": "waiting",
                    }
                )
            )
            seq += 10
        for default_rev in self.type_id.default_reviewer_ids:
            if default_rev.user_id.id in seen_users:
                continue
            seen_users.add(default_rev.user_id.id)
            commands.append(
                Command.create(
                    {
                        "sequence": default_rev.sequence or seq,
                        "user_id": default_rev.user_id.id,
                        "mandatory": default_rev.mandatory,
                        "vote": "waiting",
                    }
                )
            )
            seq += 10
        return commands

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("reference", "/") == "/":
                vals["reference"] = seq.next_by_code("complete.approval.request") or "APR/NEW"
        records = super().create(vals_list)
        for rec in records:
            if not rec.reviewer_ids and rec.type_id:
                rec.reviewer_ids = rec._prepare_default_reviewer_commands()
        return records

    def _validate_before_submit(self):
        self.ensure_one()
        if self.type_id.amount_policy == "required" and not self.amount:
            raise UserError(
                self.env._("An amount is required for approval type '%s'.", self.type_id.name)
            )
        if self.type_id.period_policy == "required" and (not self.date_start or not self.date_end):
            raise UserError(
                self.env._("Start and End dates are required for '%s'.", self.type_id.name)
            )
        if self.date_start and self.date_end and self.date_end < self.date_start:
            raise UserError(self.env._("End Date cannot be earlier than Start Date."))
        if self.type_id.partner_policy == "required" and not self.partner_id:
            raise UserError(self.env._("A counterparty is required for '%s'.", self.type_id.name))
        if self.type_id.reference_policy == "required" and not self.external_ref:
            raise UserError(
                self.env._("An external reference is required for '%s'.", self.type_id.name)
            )
        if len(self.reviewer_ids) < self.type_id.min_approvals:
            raise UserError(
                self.env._(
                    "At least %(needed)s reviewer(s) are required before submitting.",
                    needed=self.type_id.min_approvals,
                )
            )

    def action_submit(self):
        for rec in self:
            if rec.decision_state != "draft":
                raise UserError(self.env._("Only draft requests can be submitted."))
            rec._validate_before_submit()
            ordered = rec.reviewer_ids.sorted(key=lambda r: (r.sequence, r.id))
            if rec.type_id.sequential_flow:
                ordered[0].vote = "pending"
                ordered[1:].write({"vote": "waiting"})
            else:
                ordered.write({"vote": "pending"})
            rec.decision_state = "submitted"
            rec.message_post(body=self.env._("Approval request submitted for review."))
        return True

    def _get_current_pending_reviewer(self):
        self.ensure_one()
        reviewer = self.reviewer_ids.filtered(
            lambda r: r.user_id.id == self.env.uid and r.vote == "pending"
        )[:1]
        if not reviewer:
            raise UserError(self.env._("You do not have a pending approval step on this request."))
        return reviewer

    def action_approve(self, comment=None):
        now = fields.Datetime.now()
        for rec in self:
            if rec.decision_state != "submitted":
                raise UserError(self.env._("Only submitted requests can be approved."))
            reviewer = rec._get_current_pending_reviewer()
            vals = {"vote": "approved", "decided_at": now}
            if comment:
                vals["comment"] = comment
            reviewer.write(vals)

            mandatory_remaining = rec.reviewer_ids.filtered(
                lambda r: r.mandatory and r.vote != "approved"
            )
            approved_total = len(rec.reviewer_ids.filtered(lambda r: r.vote == "approved"))
            if not mandatory_remaining and approved_total >= rec.type_id.min_approvals:
                rec.reviewer_ids.filtered(lambda r: r.vote in ("waiting", "pending")).write(
                    {"vote": "cancelled"}
                )
                rec.decision_state = "approved"
                rec.message_post(body=self.env._("Approval request fully approved."))
            elif rec.type_id.sequential_flow:
                next_waiting = rec.reviewer_ids.filtered(lambda r: r.vote == "waiting").sorted(
                    key=lambda r: (r.sequence, r.id)
                )[:1]
                if next_waiting:
                    next_waiting.vote = "pending"
        return True

    def action_refuse(self, comment=None):
        now = fields.Datetime.now()
        for rec in self:
            if rec.decision_state != "submitted":
                raise UserError(self.env._("Only submitted requests can be refused."))
            reviewer = rec._get_current_pending_reviewer()
            vals = {"vote": "refused", "decided_at": now}
            if comment:
                vals["comment"] = comment
            reviewer.write(vals)
            rec.reviewer_ids.filtered(lambda r: r.vote in ("waiting", "pending")).write(
                {"vote": "cancelled"}
            )
            rec.decision_state = "refused"
            rec.message_post(
                body=self.env._(
                    "Approval request refused by %s.", self.env.user.display_name
                )
            )
        return True

    def action_withdraw(self):
        for rec in self:
            if rec.decision_state not in ("draft", "submitted"):
                raise UserError(self.env._("Only draft or pending requests can be cancelled."))
            rec.reviewer_ids.write({"vote": "cancelled"})
            rec.decision_state = "cancelled"
        return True

    def action_reopen(self):
        for rec in self:
            if rec.decision_state not in ("refused", "cancelled"):
                raise UserError(self.env._("Only refused or cancelled requests can be reopened."))
            rec.reviewer_ids.write({"vote": "waiting", "decided_at": False, "comment": False})
            rec.decision_state = "draft"
        return True


class CompleteApprovalReviewer(models.Model):
    _name = "complete.approval.reviewer"
    _description = "Approval Request Reviewer"
    _order = "sequence, id"

    request_id = fields.Many2one(
        comodel_name="complete.approval.request",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    user_id = fields.Many2one(comodel_name="res.users", required=True)
    mandatory = fields.Boolean(default=True)
    vote = fields.Selection(
        selection=[
            ("waiting", "Waiting"),
            ("pending", "To Approve"),
            ("approved", "Approved"),
            ("refused", "Refused"),
            ("cancelled", "Cancelled"),
        ],
        default="waiting",
        required=True,
        readonly=True,
    )
    decided_at = fields.Datetime(readonly=True)
    comment = fields.Char()
