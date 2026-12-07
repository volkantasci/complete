# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError


class CompleteApprovalActivity(models.Model):
    _inherit = "mail.activity"

    approval_request_id = fields.Many2one(
        "approval.request",
        "Approval Request",
        compute="_eval_approval_request",
        search="_search_approval_request",
    )
    approver_id = fields.Many2one(
        "approval.approver",
        "Approver",
        compute="_eval_linked_approver",
    )

    @api.depends("res_model", "res_id")
    def _eval_approval_request(self) -> None:
        request_ids = [
            act.res_id
            for act in self
            if act.res_model == "approval.request" and act.res_id
        ]
        existing_ids = set(
            self.env["approval.request"].sudo().browse(request_ids).exists().ids
        )
        for act in self:
            if act.res_model == "approval.request" and act.res_id in existing_ids:
                act.approval_request_id = act.res_id
            else:
                act.approval_request_id = False

    @api.model
    def _search_approval_request(self, operator: str, value: Any) -> list[Any]:
        if operator in ("=", "!=") and not value:
            if operator == "=":
                return [("res_model", "!=", "approval.request")]
            return [("res_model", "=", "approval.request"), ("res_id", "!=", False)]
        return [
            ("res_model", "=", "approval.request"),
            ("res_id", operator, value),
        ]

    @api.depends("res_model", "res_id", "user_id", "activity_type_id")
    def _eval_linked_approver(self) -> None:
        approval_type = self.env.ref(
            "approvals.mail_activity_data_approval",
            raise_if_not_found=False,
        )
        candidates = self.filtered(
            lambda act: approval_type
            and act.activity_type_id == approval_type
            and act.res_model == "approval.request"
            and act.res_id
            and act.user_id
        )
        lookup: dict[tuple[int, int], int] = {}
        if candidates:
            rows = self.env["approval.approver"].sudo().search(
                [
                    ("request_id", "in", list({act.res_id for act in candidates})),
                    ("user_id", "in", candidates.mapped("user_id").ids),
                ]
            )
            lookup = {(row.request_id.id, row.user_id.id): row.id for row in rows}
        for act in self:
            if act in candidates:
                act.approver_id = lookup.get((act.res_id, act.user_id.id), False)
            else:
                act.approver_id = False

    def _store_activity_fields(self, res: Store.FieldList) -> None:
        super()._store_activity_fields(res)
        res.one("approver_id", ["status", "user_id"])


class CompleteApprovalActivityType(models.Model):
    _inherit = "mail.activity.type"

    def unlink(self) -> bool:
        if not self.env.context.get("module_uninstall"):
            protected = self.env.ref(
                "approvals.mail_activity_data_approval",
                raise_if_not_found=False,
            )
            if protected and protected in self:
                raise UserError(
                    _("The built-in Approval activity type cannot be deleted.")
                )
        return super().unlink()
