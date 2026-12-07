# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from typing import Any

from odoo import _, api, fields, models
from odoo.exceptions import AccessError

LOCKED_LINE_STAGES: frozenset[str] = frozenset({"pending", "approved", "refused"})


class CompleteApprovalProductLine(models.Model):
    _name = "approval.product.line"
    _description = "Approval Product Line"
    _check_company_auto = True

    approval_request_id = fields.Many2one(
        "approval.request",
        "Approval Request",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        related="approval_request_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    product_id = fields.Many2one(
        "product.product",
        "Products",
        check_company=True,
        index=True,
    )
    description = fields.Char(
        "Description",
        required=True,
        compute="_eval_line_description",
        store=True,
        readonly=False,
        precompute=True,
    )
    product_uom_id = fields.Many2one(
        "uom.uom",
        "Unit",
        compute="_eval_line_uom",
        store=True,
        readonly=False,
        precompute=True,
    )
    quantity = fields.Float("Quantity", default=1.0)

    @api.depends("product_id")
    def _eval_line_description(self) -> None:
        for line in self:
            if line.product_id:
                line.description = (
                    line.product_id.description_purchase or line.product_id.display_name
                )
            elif not line.description:
                line.description = ""

    @api.depends("product_id")
    def _eval_line_uom(self) -> None:
        for line in self:
            if line.product_id:
                line.product_uom_id = line.product_id.uom_id

    def _guard_parent_locked(self) -> None:
        if self.env.is_superuser() or self.env.user.has_group("approvals.group_approval_manager"):
            return
        viewer_id = self.env.uid
        for line in self:
            req = line.approval_request_id
            if req.request_owner_id.id == viewer_id and req.request_status in LOCKED_LINE_STAGES:
                raise AccessError(
                    _(
                        "Cancel the approval request and return it to draft "
                        "before modifying product lines."
                    )
                )

    def write(self, vals: dict[str, Any]) -> bool:
        self._guard_parent_locked()
        return super().write(vals)

    def unlink(self) -> bool:
        self._guard_parent_locked()
        return super().unlink()
