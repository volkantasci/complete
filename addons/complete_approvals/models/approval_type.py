# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models

FIELD_REQUIREMENT = [
    ("none", "Hidden"),
    ("optional", "Optional"),
    ("required", "Required"),
]


class CompleteApprovalType(models.Model):
    _name = "complete.approval.type"
    _description = "Approval Request Type"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(string="Code")
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(translate=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
    )
    min_approvals = fields.Integer(
        string="Minimum Approvals",
        default=1,
        required=True,
    )
    sequential_flow = fields.Boolean(
        string="Sequential Approval Order",
        help="When enabled, reviewers are notified and allowed to decide one by one in sequence.",
    )
    include_manager = fields.Boolean(
        string="Include Direct Manager",
        default=True,
        help="Automatically include the requester's direct HR manager as a mandatory reviewer.",
    )
    amount_policy = fields.Selection(FIELD_REQUIREMENT, default="optional", required=True)
    period_policy = fields.Selection(FIELD_REQUIREMENT, default="none", required=True)
    partner_policy = fields.Selection(FIELD_REQUIREMENT, default="none", required=True)
    reference_policy = fields.Selection(FIELD_REQUIREMENT, default="optional", required=True)
    default_reviewer_ids = fields.One2many(
        comodel_name="complete.approval.type.reviewer",
        inverse_name="type_id",
        string="Default Reviewers",
    )


class CompleteApprovalTypeReviewer(models.Model):
    _name = "complete.approval.type.reviewer"
    _description = "Default Approval Type Reviewer"
    _order = "sequence, id"

    type_id = fields.Many2one(
        comodel_name="complete.approval.type",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    user_id = fields.Many2one(comodel_name="res.users", required=True)
    mandatory = fields.Boolean(default=True)
