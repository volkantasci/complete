# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError

APPROVER_STAGE_CHOICES: list[tuple[str, str]] = [
    ("new", "New"),
    ("pending", "To Approve"),
    ("approved", "Approved"),
    ("refused", "Refused"),
    ("cancel", "Cancel"),
]


class CompleteApprovalApprover(models.Model):
    _name = "approval.approver"
    _description = "Approval Request Approver"
    _rec_name = "user_id"
    _check_company_auto = True

    _unique_request_user = models.Constraint(
        "UNIQUE(request_id, user_id)",
        "A user can only be assigned once as an approver on the same request.",
    )

    user_id = fields.Many2one(
        "res.users",
        "Approver",
        required=True,
        check_company=True,
        domain=(
            "[('id', 'not in', existing_request_user_ids), "
            "('company_ids', 'in', company_id), ('share', '=', False)]"
        ),
    )
    existing_request_user_ids = fields.Many2many(
        "res.users",
        string="Excluded Users",
        compute="_eval_existing_request_users",
    )
    status = fields.Selection(
        APPROVER_STAGE_CHOICES,
        "Status",
        default="new",
        readonly=True,
    )
    request_id = fields.Many2one(
        "approval.request",
        "Request",
        ondelete="cascade",
        check_company=True,
        index="btree_not_null",
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        related="request_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    required = fields.Boolean("Required", default=False, readonly=True)
    category_approver = fields.Boolean(
        "From Category",
        compute="_eval_edit_flags",
    )
    can_edit = fields.Boolean(
        "Can Edit Line",
        compute="_eval_edit_flags",
    )
    can_edit_user_id = fields.Boolean(
        "Can Edit User",
        compute="_eval_edit_flags",
    )

    @api.depends("request_id.approver_ids.user_id", "request_id.request_owner_id")
    def _eval_existing_request_users(self) -> None:
        for line in self:
            siblings = line.request_id.approver_ids.filtered(lambda row, cur=line: row != cur)
            excluded = siblings.mapped("user_id")
            if line.request_id.request_owner_id:
                excluded |= line.request_id.request_owner_id
            line.existing_request_user_ids = excluded

    @api.depends(
        "request_id.request_status",
        "request_id.category_id.approver_ids.user_id",
        "user_id",
    )
    @api.depends_context("uid")
    def _eval_edit_flags(self) -> None:
        is_officer = self.env.user.has_group("approvals.group_approval_user")
        viewer_id = self.env.uid
        for line in self:
            default_users = line.request_id.category_id.approver_ids.mapped("user_id")
            from_cat = bool(line.user_id and line.user_id in default_users)
            line.category_approver = from_cat
            is_draft = line.request_id.request_status == "new"
            line.can_edit = bool(is_officer and is_draft)
            is_saved_self = bool(line._origin.id and line.user_id.id == viewer_id)
            line.can_edit_user_id = bool(
                is_officer or (is_draft and not from_cat and not is_saved_self)
            )

    @api.constrains("request_id", "user_id")
    def _check_distinct_request_approver(self) -> None:
        for line in self:
            if not line.request_id or not line.user_id:
                continue
            duplicates = line.request_id.approver_ids.filtered(
                lambda row, cur=line: row.user_id == cur.user_id and row.id != cur.id
            )
            if duplicates:
                raise ValidationError(
                    _("Each user may only be assigned once as an approver on a request.")
                )

    def write(self, vals: dict[str, Any]) -> bool:
        if "request_id" in vals:
            target_req_id = vals["request_id"]
            for line in self:
                if line.request_id and target_req_id != line.request_id.id:
                    raise AccessError(
                        _("Approver lines cannot be reassigned to a different approval request.")
                    )
        if (
            "required" in vals
            and not self.env.is_superuser()
            and not self.env.user.has_group("approvals.group_approval_user")
        ):
            raise AccessError(
                _("Only Approval Officers may change whether an approver is required.")
            )
        if (
            "user_id" in vals
            and not self.env.is_superuser()
            and not self.env.user.has_group("approvals.group_approval_user")
        ):
            new_uid = vals["user_id"]
            for line in self:
                if line.user_id.id == self.env.uid and new_uid != self.env.uid:
                    raise AccessError(
                        _("You cannot remove yourself as an assigned approver once saved.")
                    )

        watch_status = "status" in vals
        affected_requests = (
            self.mapped("request_id") if watch_status else self.env["approval.request"]
        )
        prior_stages = {req.id: req.request_status for req in affected_requests}

        result = super().write(vals)
        if watch_status and affected_requests:
            affected_requests._after_approver_status_change(prior_stages)
        return result

    def action_approve(self) -> None:
        for line in self:
            line.request_id.action_approve(approver=line)

    def action_refuse(self) -> None:
        for line in self:
            line.request_id.action_refuse(approver=line)

    def _create_activity(self) -> None:
        approval_type = self.env.ref(
            "approvals.mail_activity_data_approval", raise_if_not_found=False
        )
        if not approval_type:
            return
        activity_model = self.env["mail.activity"].sudo()
        today = fields.Date.context_today(self)
        for line in self:
            if not line.request_id or not line.user_id:
                continue
            existing = activity_model.search_count(
                [
                    ("res_model", "=", "approval.request"),
                    ("res_id", "=", line.request_id.id),
                    ("user_id", "=", line.user_id.id),
                    ("activity_type_id", "=", approval_type.id),
                ]
            )
            if existing:
                continue
            line.request_id.sudo().activity_schedule(
                activity_type_id=approval_type.id,
                user_id=line.user_id.id,
                date_deadline=today,
            )
