# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import base64
from typing import Any

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

REQUEST_STAGE_CHOICES: list[tuple[str, str]] = [
    ("new", "To Submit"),
    ("pending", "Submitted"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("cancel", "Canceled"),
]

LOCKED_OWNER_STAGES: frozenset[str] = frozenset({"pending", "approved", "refused"})
DIRECT_DECISION_STAGES: frozenset[str] = frozenset({"approved", "refused"})
SAFE_MAIL_FIELDS: frozenset[str] = frozenset(
    {
        "message_main_attachment_id",
        "message_follower_ids",
        "message_ids",
        "activity_ids",
    }
)


class CompleteApprovalRequest(models.Model):
    _name = "approval.request"
    _description = "Approval Request"
    _inherit = ["mail.thread.main.attachment", "mail.activity.mixin"]
    _order = "name"
    _mail_post_access = "read"
    _check_company_auto = True

    name = fields.Char("Approval Subject", tracking=True)
    active = fields.Boolean("Active", default=True, tracking=True)
    category_id = fields.Many2one(
        "approval.category",
        "Category",
        required=True,
        index=True,
    )
    category_image = fields.Binary(
        "Category Illustration",
        related="category_id.image",
    )
    approver_ids = fields.One2many(
        "approval.approver",
        "request_id",
        string="Approvers",
        check_company=True,
        compute="_build_default_approvers",
        store=True,
        readonly=False,
    )
    user_ids = fields.Many2many(
        "res.users",
        string="Approver Users",
        compute="_eval_approver_users",
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        related="category_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    date = fields.Datetime("Date")
    date_start = fields.Datetime("Request Start")
    date_end = fields.Datetime("Request To")
    quantity = fields.Float("Quantity")
    location = fields.Char("Location")
    date_confirmed = fields.Datetime("Submitted Date", readonly=True, copy=False)
    partner_id = fields.Many2one("res.partner", "Contact", check_company=True)
    reference = fields.Char("Reference")
    amount = fields.Float("Amount")
    reason = fields.Html("Description")

    request_status = fields.Selection(
        REQUEST_STAGE_CHOICES,
        "Request Status",
        default="new",
        compute="_eval_request_lifecycle",
        store=True,
        index=True,
        tracking=True,
        group_expand=True,
        copy=False,
    )
    request_owner_id = fields.Many2one(
        "res.users",
        "Request Owner",
        check_company=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False), ('company_ids', 'in', company_id)]",
        tracking=True,
    )
    user_status = fields.Selection(
        REQUEST_STAGE_CHOICES,
        "My Decision",
        compute="_eval_viewer_status",
    )
    has_access_to_request = fields.Boolean(
        "Owner With Officer Rights",
        compute="_eval_viewer_permissions",
    )
    change_request_owner = fields.Boolean(
        "Can Reassign Owner",
        compute="_eval_viewer_permissions",
    )
    attachment_ids = fields.One2many(
        "ir.attachment",
        "res_id",
        string="Attachments",
        domain=[("res_model", "=", "approval.request")],
    )
    attachment_number = fields.Integer(
        "Document Count",
        compute="_eval_attachment_total",
    )
    product_line_ids = fields.One2many(
        "approval.product.line",
        "approval_request_id",
        string="Products",
        check_company=True,
    )
    approval_properties = fields.Properties(
        "Properties",
        definition="category_id.approval_properties_definition",
        copy=True,
    )

    has_date = fields.Selection(string="Date Policy", related="category_id.has_date")
    has_period = fields.Selection(string="Period Policy", related="category_id.has_period")
    has_quantity = fields.Selection(string="Quantity Policy", related="category_id.has_quantity")
    has_amount = fields.Selection(string="Amount Policy", related="category_id.has_amount")
    has_reference = fields.Selection(string="Reference Policy", related="category_id.has_reference")
    has_partner = fields.Selection(string="Contact Policy", related="category_id.has_partner")
    has_payment_method = fields.Selection(
        string="Payment Policy", related="category_id.has_payment_method"
    )
    has_location = fields.Selection(string="Location Policy", related="category_id.has_location")
    has_product = fields.Selection(string="Product Policy", related="category_id.has_product")
    requirer_document = fields.Selection(related="category_id.requirer_document")
    approval_minimum = fields.Integer(related="category_id.approval_minimum")
    automated_sequence = fields.Boolean(related="category_id.automated_sequence")

    def _resolve_owner_employee(self) -> models.Model:
        self.ensure_one()
        employee_model = self.env["hr.employee"].sudo()
        if not self.request_owner_id:
            return employee_model
        if self.company_id:
            scoped = employee_model.search(
                [
                    ("user_id", "=", self.request_owner_id.id),
                    ("company_id", "=", self.company_id.id),
                ],
                limit=1,
            )
            if scoped:
                return scoped
        return employee_model.search(
            [("user_id", "=", self.request_owner_id.id)],
            limit=1,
        )

    @api.depends("category_id", "request_owner_id")
    def _build_default_approvers(self) -> None:
        for req in self:
            if req._origin.id and req._origin.request_status != "new":
                continue
            if not req.category_id:
                req.approver_ids = [Command.clear()]
                continue
            entries: list[tuple[int, bool]] = []
            seen_ids: set[int] = set()
            if req.category_id.manager_approval and req.request_owner_id:
                owner_emp = req._resolve_owner_employee()
                manager_user = owner_emp.parent_id.user_id if owner_emp.parent_id else False
                if manager_user and manager_user.id not in seen_ids:
                    entries.append((manager_user.id, True))
                    seen_ids.add(manager_user.id)
            for cat_line in req.category_id.approver_ids:
                uid = cat_line.user_id.id
                if uid and uid not in seen_ids:
                    entries.append((uid, bool(cat_line.required)))
                    seen_ids.add(uid)
            commands = [Command.clear()]
            for uid, is_required in entries:
                commands.append(
                    Command.create(
                        {
                            "user_id": uid,
                            "required": is_required,
                            "status": "new",
                        }
                    )
                )
            req.approver_ids = commands

    @api.depends("approver_ids.user_id")
    def _eval_approver_users(self) -> None:
        for req in self:
            req.user_ids = req.approver_ids.mapped("user_id")

    @api.depends("approver_ids.status", "approver_ids.required", "category_id.approval_minimum")
    def _eval_request_lifecycle(self) -> None:
        for req in self:
            lines = req.approver_ids
            if not lines:
                req.request_status = "new"
                continue
            stage_set = set(lines.mapped("status"))
            if "cancel" in stage_set:
                req.request_status = "cancel"
            elif "refused" in stage_set:
                req.request_status = "refused"
            elif "new" in stage_set:
                req.request_status = "new"
            else:
                mandatory = lines.filtered("required")
                mandatory_done = all(row.status == "approved" for row in mandatory)
                approved_total = sum(1 for row in lines if row.status == "approved")
                threshold = min(req.approval_minimum or 1, len(lines))
                if mandatory_done and approved_total >= threshold:
                    req.request_status = "approved"
                else:
                    req.request_status = "pending"

    @api.depends("approver_ids.status", "approver_ids.user_id")
    @api.depends_context("uid")
    def _eval_viewer_status(self) -> None:
        viewer_id = self.env.uid
        for req in self:
            matched = req.approver_ids.filtered(lambda row: row.user_id.id == viewer_id)[:1]
            req.user_status = matched.status if matched else False

    @api.depends("request_owner_id")
    @api.depends_context("uid")
    def _eval_viewer_permissions(self) -> None:
        is_officer = self.env.user.has_group("approvals.group_approval_user")
        viewer_id = self.env.uid
        for req in self:
            req.change_request_owner = is_officer
            req.has_access_to_request = bool(is_officer and req.request_owner_id.id == viewer_id)

    def _eval_attachment_total(self) -> None:
        counts: dict[int, int] = {}
        if self.ids:
            grouped = self.env["ir.attachment"].sudo()._read_group(
                [("res_model", "=", "approval.request"), ("res_id", "in", self.ids)],
                ["res_id"],
                ["__count"],
            )
            counts = {res_id: total for res_id, total in grouped if res_id}
        for req in self:
            req.attachment_number = counts.get(req.id, 0)

    @api.constrains("date_start", "date_end")
    def _check_period_bounds(self) -> None:
        for req in self:
            if req.date_start and req.date_end and req.date_start > req.date_end:
                raise ValidationError(
                    _("The Request Start date and time cannot be later than Request To.")
                )

    @api.constrains("approver_ids")
    def _check_unique_approvers(self) -> None:
        for req in self:
            users = req.approver_ids.mapped("user_id")
            if len(users) != len(req.approver_ids):
                raise ValidationError(
                    _("A user cannot be added more than once as an approver on the same request.")
                )

    def _track_subtype(self, init_values: dict[str, Any]) -> models.Model:
        self.ensure_one()
        if "request_status" in init_values:
            return self.env.ref("approvals.mt_approval_request_status")
        return super()._track_subtype(init_values)

    def _guard_owner_edit(self, vals: dict[str, Any]) -> None:
        if self.env.is_superuser() or self.env.user.has_group("approvals.group_approval_manager"):
            return
        if vals.get("request_status") in DIRECT_DECISION_STAGES:
            raise AccessError(
                _("Request status cannot be changed directly to Approved or Refused.")
            )
        meaningful_keys = set(vals) - SAFE_MAIL_FIELDS
        if not meaningful_keys:
            return
        is_officer = self.env.user.has_group("approvals.group_approval_user")
        if meaningful_keys == {"active"} and is_officer:
            return
        is_cancel_only = (
            meaningful_keys == {"request_status"} and vals.get("request_status") == "cancel"
        )
        if is_cancel_only:
            return
        viewer_id = self.env.uid
        for req in self:
            if req.request_owner_id.id == viewer_id and req.request_status in LOCKED_OWNER_STAGES:
                raise AccessError(
                    _(
                        "This request is already %(stage)s. Cancel it and move it back to draft "
                        "before editing.",
                        stage=dict(REQUEST_STAGE_CHOICES).get(
                            req.request_status, req.request_status
                        ),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list: list[dict[str, Any]]) -> CompleteApprovalRequest:
        is_privileged = self.env.is_superuser() or self.env.user.has_group(
            "approvals.group_approval_manager"
        )
        category_model = self.env["approval.category"].sudo()
        prepared: list[dict[str, Any]] = []
        for raw_vals in vals_list:
            vals = dict(raw_vals)
            if not is_privileged and vals.get("request_status") in DIRECT_DECISION_STAGES:
                raise AccessError(
                    _("Approval requests cannot be created directly as Approved or Refused.")
                )
            cat_id = vals.get("category_id")
            if cat_id:
                category = category_model.browse(cat_id)
                raw_name = (vals.get("name") or "").strip()
                if category.automated_sequence and raw_name in ("", "New", _("New"), "/"):
                    if not category.sequence_id:
                        category._sync_category_sequence()
                    vals["name"] = category.sequence_id.next_by_id()
                elif not raw_name:
                    vals["name"] = category.name
            prepared.append(vals)

        records = super().create(prepared)
        for req in records:
            if req.request_owner_id.partner_id:
                req.sudo().message_subscribe(partner_ids=req.request_owner_id.partner_id.ids)
        return records

    def write(self, vals: dict[str, Any]) -> bool:
        self._guard_owner_edit(vals)
        if set(vals) == {"request_status"} and vals.get("request_status") == "cancel":
            self.action_cancel()
            return True
        result = super().write(vals)
        if "request_owner_id" in vals:
            for req in self:
                if req.request_owner_id.partner_id:
                    req.sudo().message_subscribe(partner_ids=req.request_owner_id.partner_id.ids)
        return result

    def unlink(self) -> bool:
        if any(req.request_status == "approved" for req in self):
            raise UserError(
                _("Approved requests cannot be deleted. Please archive them instead.")
            )
        attachments = self.env["ir.attachment"].sudo().search(
            [("res_model", "=", "approval.request"), ("res_id", "in", self.ids)]
        )
        if attachments:
            attachments.with_context(approvals_deleting_request=True).unlink()
        return super().unlink()

    def _clear_open_approval_activities(self) -> None:
        if not self.ids:
            return
        approval_type = self.env.ref(
            "approvals.mail_activity_data_approval", raise_if_not_found=False
        )
        if not approval_type:
            return
        stale = self.env["mail.activity"].sudo().search(
            [
                ("res_model", "=", "approval.request"),
                ("res_id", "in", self.ids),
                ("activity_type_id", "=", approval_type.id),
            ]
        )
        if stale:
            stale.unlink()

    def _complete_approver_activities(self, approver_lines: models.Model, feedback: str) -> None:
        approval_type = self.env.ref(
            "approvals.mail_activity_data_approval", raise_if_not_found=False
        )
        if not approval_type or not approver_lines:
            return
        activity_model = self.env["mail.activity"].sudo()
        for line in approver_lines:
            tasks = activity_model.search(
                [
                    ("res_model", "=", "approval.request"),
                    ("res_id", "=", line.request_id.id),
                    ("user_id", "=", line.user_id.id),
                    ("activity_type_id", "=", approval_type.id),
                ]
            )
            if tasks:
                tasks.action_feedback(feedback=feedback)

    def _notify_owner_decision(self, final_stage: str) -> None:
        for req in self:
            owner_partner = req.request_owner_id.partner_id
            if not owner_partner:
                continue
            if final_stage == "approved":
                body = _("Approval request %(subject)s has been approved.", subject=req.name)
            else:
                body = _("Approval request %(subject)s has been refused.", subject=req.name)
            req.sudo().message_post(
                body=body,
                partner_ids=owner_partner.ids,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )

    def _after_approver_status_change(self, previous_stages: dict[int, str]) -> None:
        if not self:
            return
        self.flush_recordset(["request_status"])
        skip_notify = bool(self.env.context.get("approvals_skip_owner_notify"))
        for req in self:
            prior = previous_stages.get(req.id)
            current = req.request_status
            if prior == current:
                continue
            if current in ("approved", "refused", "cancel"):
                req._clear_open_approval_activities()
            if current in ("approved", "refused") and not skip_notify:
                req._notify_owner_decision(current)

    def _resolve_target_approvers(self, approver: models.Model | None) -> models.Model:
        if approver is not None:
            return approver
        return self.mapped("approver_ids").filtered(lambda row: row.user_id == self.env.user)

    def _check_decision_rights(self, lines: models.Model) -> None:
        if self.env.is_superuser():
            return
        is_manager = self.env.user.has_group("approvals.group_approval_manager")
        for line in lines:
            if line.request_id.request_owner_id == self.env.user:
                raise AccessError(_("You cannot approve or refuse your own approval request."))
            if line.user_id != self.env.user and not is_manager:
                raise AccessError(_("You may only submit a decision for your own approver line."))

    def action_confirm(self) -> None:
        self.check_access("write")
        now = fields.Datetime.now()
        for req in self:
            if req.category_id.manager_approval:
                owner_emp = req._resolve_owner_employee()
                if not owner_emp or not owner_emp.parent_id:
                    raise UserError(
                        _(
                            "This category requires approval from the requester's manager, "
                            "but %(owner)s has no manager configured on their employee record.",
                            owner=req.request_owner_id.display_name,
                        )
                    )
                manager_user = owner_emp.parent_id.user_id
                if not manager_user:
                    raise UserError(
                        _(
                            "This category requires approval from %(manager)s, "
                            "who does not have a linked user account.",
                            manager=owner_emp.parent_id.display_name,
                        )
                    )
                if manager_user not in req.approver_ids.mapped("user_id"):
                    raise UserError(
                        _(
                            "Submission blocked: %(manager)s must remain in the approvers list "
                            "for this category.",
                            manager=manager_user.display_name,
                        )
                    )
            if len(req.approver_ids) < req.approval_minimum:
                raise UserError(
                    _(
                        "At least %(minimum)s approver(s) must be assigned before submitting "
                        "this request.",
                        minimum=req.approval_minimum,
                    )
                )
            if req.requirer_document == "required" and req.attachment_number < 1:
                raise UserError(
                    _("Attach at least one supporting document before submitting this request.")
                )

            draft_lines = req.approver_ids.filtered(lambda row: row.status == "new")
            if draft_lines:
                draft_lines.sudo().write({"status": "pending"})
                draft_lines._create_activity()
                partner_ids = draft_lines.mapped("user_id.partner_id").ids
                if partner_ids:
                    req.sudo().message_subscribe(partner_ids=partner_ids)
            super(CompleteApprovalRequest, req.sudo()).write({"date_confirmed": now})

    def action_approve(self, approver: models.Model | None = None) -> None:
        lines = self._resolve_target_approvers(approver)
        if not lines:
            return
        self._check_decision_rights(lines)
        actionable = lines.filtered(lambda row: row.status != "approved")
        if not actionable:
            return
        self._complete_approver_activities(actionable, _("Approved"))
        actionable.sudo().write({"status": "approved"})

    def action_refuse(self, approver: models.Model | None = None) -> None:
        lines = self._resolve_target_approvers(approver)
        if not lines:
            return
        self._check_decision_rights(lines)
        actionable = lines.filtered(lambda row: row.status != "refused")
        if not actionable:
            return
        self._complete_approver_activities(actionable, _("Refused"))
        actionable.sudo().write({"status": "refused"})

    def action_withdraw(self, approver: models.Model | None = None) -> None:
        lines = self._resolve_target_approvers(approver)
        if not lines:
            return
        if not self.env.is_superuser() and not self.env.user.has_group(
            "approvals.group_approval_manager"
        ):
            for line in lines:
                if line.user_id != self.env.user:
                    raise AccessError(_("You can only withdraw your own approval decision."))
        decided = lines.filtered(lambda row: row.status in ("approved", "refused"))
        if not decided:
            return
        decided.sudo().write({"status": "pending"})
        reopened = decided.filtered(lambda row: row.request_id.request_status == "pending")
        if reopened:
            reopened._create_activity()

    def action_draft(self) -> None:
        is_officer = self.env.is_superuser() or self.env.user.has_group(
            "approvals.group_approval_user"
        )
        for req in self:
            is_approver = self.env.user in req.approver_ids.mapped("user_id")
            if not is_officer and not is_approver:
                raise AccessError(
                    _(
                        "Only an assigned approver or an Approval Officer can move a "
                        "canceled request back to draft."
                    )
                )
            req.approver_ids.sudo().write({"status": "new"})

    def action_cancel(self) -> None:
        is_officer = self.env.is_superuser() or self.env.user.has_group(
            "approvals.group_approval_user"
        )
        for req in self:
            if not is_officer and req.request_owner_id != self.env.user:
                raise AccessError(
                    _("Only the request owner or an Approval Officer can cancel this request.")
                )
            req._clear_open_approval_activities()
            if req.approver_ids:
                req.approver_ids.sudo().write({"status": "cancel"})

    def _action_force_approval(self) -> None:
        if not self.env.is_superuser() and not self.env.user.has_group(
            "approvals.group_approval_user"
        ):
            raise AccessError(_("Only Approval Officers can execute Force Approval."))
        eligible = self.filtered(lambda req: req.request_status in ("pending", "refused"))
        for req in eligible:
            if req.approver_ids:
                req.approver_ids.sudo().with_context(approvals_skip_owner_notify=True).write(
                    {"status": "approved"}
                )
            req._clear_open_approval_activities()
            owner_partners = req.request_owner_id.partner_id.ids
            req.sudo().message_post(
                body=_(
                    "Force approval applied by %(actor)s (officer override).",
                    actor=self.env.user.display_name,
                ),
                partner_ids=owner_partners,
                message_type="notification",
                subtype_xmlid="mail.mt_note",
            )

    def action_get_attachment_view(self) -> dict[str, Any]:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Documents"),
            "res_model": "ir.attachment",
            "view_mode": "kanban,list,form",
            "domain": [("res_model", "=", "approval.request"), ("res_id", "=", self.id)],
            "context": {
                "default_res_model": "approval.request",
                "default_res_id": self.id,
            },
        }

    def action_attach_files(self, files: list[dict[str, Any]]) -> list[int]:
        self.ensure_one()
        self.check_access("read")
        created_ids: list[int] = []
        attachment_model = self.env["ir.attachment"].sudo()
        for item in files or []:
            filename = (item.get("name") or "").strip()
            payload = item.get("datas")
            if not filename or not payload:
                continue
            raw_bytes = base64.b64decode(payload) if isinstance(payload, (str, bytes)) else payload
            att_vals: dict[str, Any] = {
                "name": filename,
                "raw": raw_bytes,
                "res_model": "approval.request",
                "res_id": self.id,
            }
            if item.get("mimetype"):
                att_vals["mimetype"] = item["mimetype"]
            record = attachment_model.create(att_vals)
            created_ids.append(record.id)
        if created_ids:
            super(CompleteApprovalRequest, self.sudo()).write(
                {"message_main_attachment_id": created_ids[0]}
            )
        return created_ids
