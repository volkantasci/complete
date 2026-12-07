# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, models
from odoo.exceptions import UserError

ATTACHMENT_LOCKED_STAGES: frozenset[str] = frozenset({"approved", "refused", "cancel"})


class CompleteApprovalAttachment(models.Model):
    _inherit = "ir.attachment"

    def _assert_approval_attachments_unlocked(self) -> None:
        if self.env.context.get("approvals_deleting_request"):
            return
        request_ids = {
            att.res_id
            for att in self
            if att.res_model == "approval.request" and att.res_id
        }
        if not request_ids:
            return
        locked = (
            self.env["approval.request"]
            .sudo()
            .browse(list(request_ids))
            .exists()
            .filtered(lambda req: req.request_status in ATTACHMENT_LOCKED_STAGES)
        )
        if locked:
            raise UserError(
                _(
                    "Documents linked to approved, refused, or canceled approval requests "
                    "cannot be deleted or detached."
                )
            )

    def unlink(self) -> bool:
        self._assert_approval_attachments_unlocked()
        return super().unlink()

    def write(self, vals: dict[str, Any]) -> bool:
        if "res_model" in vals or "res_id" in vals:
            detaching = self.filtered(
                lambda att: att.res_model == "approval.request"
                and att.res_id
                and (
                    ("res_model" in vals and vals["res_model"] != "approval.request")
                    or ("res_id" in vals and vals["res_id"] != att.res_id)
                )
            )
            if detaching:
                detaching._assert_approval_attachments_unlocked()
        return super().write(vals)
