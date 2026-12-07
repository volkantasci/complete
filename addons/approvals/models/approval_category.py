# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import base64
from typing import Any

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import file_open

FIELD_POLICY_CHOICES: list[tuple[str, str]] = [
    ("required", "Required"),
    ("optional", "Optional"),
    ("no", "None"),
]

DOCUMENT_POLICY_CHOICES: list[tuple[str, str]] = [
    ("required", "Required"),
    ("optional", "Optional"),
]


def _load_default_category_icon() -> str:
    with file_open("approvals/static/img/cat_general.png", "rb") as stream:
        return base64.b64encode(stream.read()).decode("ascii")


class CompleteApprovalCategory(models.Model):
    _name = "approval.category"
    _description = "Approval Category"
    _order = "sequence, id"
    _check_company_auto = True

    name = fields.Char("Name", translate=True, required=True)
    company_id = fields.Many2one(
        "res.company",
        "Company",
        required=True,
        index=True,
        copy=False,
        default=lambda self: self.env.company,
    )
    active = fields.Boolean("Active", default=True)
    sequence = fields.Integer("Sequence", default=10)
    description = fields.Char("Description", translate=True)
    image = fields.Binary(
        "Image",
        default=lambda self: _load_default_category_icon(),
    )

    has_date = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Date",
        required=True,
        default="no",
    )
    has_period = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Period",
        required=True,
        default="no",
    )
    has_quantity = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Quantity",
        required=True,
        default="no",
    )
    has_amount = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Amount",
        required=True,
        default="no",
    )
    has_reference = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Reference",
        required=True,
        default="no",
        help="Capture an external document, contract, or order reference code.",
    )
    has_partner = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Contact",
        required=True,
        default="no",
    )
    has_payment_method = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Payment",
        required=True,
        default="no",
    )
    has_location = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Location",
        required=True,
        default="no",
    )
    has_product = fields.Selection(
        FIELD_POLICY_CHOICES,
        "Product",
        required=True,
        default="no",
        help="Show the Products line tab on requests; moves Quantity onto each line.",
    )
    requirer_document = fields.Selection(
        DOCUMENT_POLICY_CHOICES,
        "Document",
        required=True,
        default="optional",
    )

    approval_minimum = fields.Integer(
        "Minimum Approval",
        required=True,
        default=1,
    )
    invalid_minimum = fields.Boolean(
        "Minimum Exceeds Pool",
        compute="_eval_minimum_warning",
    )
    invalid_minimum_warning = fields.Char(
        "Minimum Warning",
        compute="_eval_minimum_warning",
    )
    manager_approval = fields.Boolean(
        "Employee's Manager",
        default=False,
        help="Automatically include the requester's HR manager as a required approver.",
    )
    user_ids = fields.Many2many(
        "res.users",
        string="Default Approver Users",
        compute="_eval_category_users",
    )
    approver_ids = fields.One2many(
        "approval.category.approver",
        "category_id",
        string="Approvers",
    )
    request_to_validate_count = fields.Integer(
        "Requests To Review",
        compute="_eval_pending_review_count",
    )

    automated_sequence = fields.Boolean(
        "Automated Sequence",
        default=False,
        help="Assign each new request subject automatically using a prefixed counter.",
    )
    sequence_code = fields.Char("Prefix Code")
    sequence_id = fields.Many2one(
        "ir.sequence",
        "Reference Sequence",
        copy=False,
        check_company=True,
    )
    approval_properties_definition = fields.PropertiesDefinition(
        "Approval Properties",
    )

    @api.depends("approver_ids.user_id")
    def _eval_category_users(self) -> None:
        for category in self:
            category.user_ids = category.approver_ids.mapped("user_id")

    @api.depends("approval_minimum", "approver_ids", "manager_approval")
    def _eval_minimum_warning(self) -> None:
        for category in self:
            pool_total = len(category.approver_ids) + (1 if category.manager_approval else 0)
            if category.approval_minimum > pool_total:
                category.invalid_minimum = True
                category.invalid_minimum_warning = _(
                    "Minimum Approval (%(needed)s) is higher than the default approver pool "
                    "(%(pool)s). Add default approvers or lower the threshold before submitting.",
                    needed=category.approval_minimum,
                    pool=pool_total,
                )
            else:
                category.invalid_minimum = False
                category.invalid_minimum_warning = False

    @api.depends_context("uid")
    def _eval_pending_review_count(self) -> None:
        counts: dict[int, int] = {}
        if self.ids:
            grouped = self.env["approval.request"]._read_group(
                [
                    ("category_id", "in", self.ids),
                    ("request_status", "=", "pending"),
                    ("approver_ids.user_id", "=", self.env.uid),
                ],
                ["category_id"],
                ["__count"],
            )
            counts = {cat.id: total for cat, total in grouped if cat}
        for category in self:
            category.request_to_validate_count = counts.get(category.id, 0)

    @api.constrains("approval_minimum", "approver_ids")
    def _check_minimum_and_approvers(self) -> None:
        for category in self:
            if category.approval_minimum < 1:
                raise ValidationError(_("Minimum Approval must be at least 1."))
            user_list = category.approver_ids.mapped("user_id")
            if len(user_list) != len(category.approver_ids):
                raise ValidationError(
                    _("A user cannot be listed more than once in the same approval category.")
                )
            required_total = len(category.approver_ids.filtered("required"))
            if category.approval_minimum < required_total:
                raise ValidationError(
                    _(
                        "Minimum Approval (%(minimum)s) cannot be less than the count of "
                        "required default approvers (%(required)s).",
                        minimum=category.approval_minimum,
                        required=required_total,
                    )
                )

    @api.constrains("automated_sequence", "sequence_code")
    def _check_sequence_prefix(self) -> None:
        for category in self:
            if category.automated_sequence and not (category.sequence_code or "").strip():
                raise ValidationError(
                    _("Please provide a Prefix Code when Automated Sequence is enabled.")
                )

    def _sync_category_sequence(self) -> None:
        sequence_model = self.env["ir.sequence"].sudo()
        for category in self:
            seq_name = f"Approval Sequence: {category.name}"
            if category.automated_sequence:
                prefix = category.sequence_code or ""
                if category.sequence_id:
                    category.sequence_id.sudo().write(
                        {
                            "name": seq_name,
                            "prefix": prefix,
                            "company_id": category.company_id.id,
                        }
                    )
                else:
                    created = sequence_model.create(
                        {
                            "name": seq_name,
                            "prefix": prefix,
                            "padding": 5,
                            "number_next": 1,
                            "number_increment": 1,
                            "company_id": category.company_id.id,
                        }
                    )
                    super(CompleteApprovalCategory, category).write({"sequence_id": created.id})
            elif category.sequence_id and category.sequence_id.company_id != category.company_id:
                category.sequence_id.sudo().write({"company_id": category.company_id.id})

    @api.model_create_multi
    def create(self, vals_list: list[dict[str, Any]]) -> CompleteApprovalCategory:
        records = super().create(vals_list)
        records.filtered("automated_sequence")._sync_category_sequence()
        return records

    def write(self, vals: dict[str, Any]) -> bool:
        result = super().write(vals)
        if {"automated_sequence", "sequence_code", "company_id", "name"} & set(vals):
            self._sync_category_sequence()
        return result

    def create_request(self) -> dict[str, Any]:
        self.ensure_one()
        default_subject = _("New") if self.automated_sequence else self.name
        return {
            "type": "ir.actions.act_window",
            "name": _("New Request"),
            "res_model": "approval.request",
            "view_mode": "form",
            "target": "current",
            "context": {
                "default_category_id": self.id,
                "default_request_owner_id": self.env.uid,
                "default_request_status": "new",
                "default_name": default_subject,
            },
        }

    def action_open_to_review(self) -> dict[str, Any]:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("%(category)s — To Review", category=self.name),
            "res_model": "approval.request",
            "view_mode": "list,form,kanban",
            "target": "current",
            "domain": [("category_id", "=", self.id)],
            "context": {
                "default_category_id": self.id,
                "search_default_filter_to_review": 1,
            },
        }


class CompleteApprovalCategoryApprover(models.Model):
    _name = "approval.category.approver"
    _description = "Approval Category Approver"
    _rec_name = "user_id"
    _check_company_auto = True

    _unique_category_user = models.Constraint(
        "UNIQUE(category_id, user_id)",
        "Each user may appear only once per approval category.",
    )

    category_id = fields.Many2one(
        "approval.category",
        "Category",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        "Company",
        related="category_id.company_id",
        store=True,
        readonly=True,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        "User",
        required=True,
        ondelete="cascade",
        check_company=True,
        domain=(
            "[('id', 'not in', existing_user_ids), "
            "('company_ids', 'in', company_id), ('share', '=', False)]"
        ),
    )
    required = fields.Boolean("Required", default=False)
    existing_user_ids = fields.Many2many(
        "res.users",
        string="Already Listed Users",
        compute="_eval_existing_users",
    )

    @api.depends("category_id.approver_ids.user_id")
    def _eval_existing_users(self) -> None:
        for line in self:
            siblings = line.category_id.approver_ids.filtered(lambda row, cur=line: row != cur)
            line.existing_user_ids = siblings.mapped("user_id")
