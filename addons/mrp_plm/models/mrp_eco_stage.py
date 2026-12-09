# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError

APPROVAL_RULE_CHOICES = [
    ("optional", "Approves, but the approval is optional"),
    ("mandatory", "Is required to approve"),
    ("comment", "Comments only"),
]

APPROVAL_OUTCOME_CHOICES = [
    ("none", "Not Yet"),
    ("comment", "Commented"),
    ("approved", "Approved"),
    ("rejected", "Rejected"),
]


class MrpEcoStage(models.Model):
    _name = "mrp.eco.stage"
    _description = "Engineering Change Stage"
    _order = "sequence, id"
    _fold_name = "folded"

    @api.model
    def _next_stage_sequence(self):
        trailing = self.search([], order="sequence desc, id desc", limit=1)
        return (trailing.sequence + 1) if trailing else 1

    name = fields.Char(translate=True, required=True, string="Name")
    sequence = fields.Integer(default=_next_stage_sequence, string="Sequence")
    folded = fields.Boolean(default=False, string="Folded in kanban view")
    allow_apply_change = fields.Boolean(
        default=False,
        help="Permits activating revision updates when an ECO sits in this stage.",
        string="Allow to apply changes",
    )
    final_stage = fields.Boolean(
        default=False,
        help="Destination stage assigned automatically once an ECO is applied.",
        string="Final Stage",
    )
    type_ids = fields.Many2many(
        "mrp.eco.type",
        "mrp_eco_stage_type_rel",
        "stage_id",
        "type_id",
        required=True,
        string="Types",
    )
    approval_template_ids = fields.One2many(
        "mrp.eco.approval.template", "stage_id", string="Approvals"
    )
    approval_roles = fields.Char(
        store=True, compute="_compute_stage_approval_meta", string="Approval Roles"
    )
    is_blocking = fields.Boolean(
        store=True, compute="_compute_stage_approval_meta", string="Blocking Stage"
    )
    legend_normal = fields.Char(
        default="In Progress", translate=True, required=True, string="Grey Kanban Label"
    )
    legend_blocked = fields.Char(
        default="Blocked", translate=True, required=True, string="Red Kanban Label"
    )
    legend_done = fields.Char(
        default="Ready", translate=True, required=True, string="Green Kanban Label"
    )
    description = fields.Text(string="Stage Guidance")

    @api.depends("approval_template_ids.name", "approval_template_ids.approval_type")
    def _compute_stage_approval_meta(self):
        for stg in self:
            titles = [row.name for row in stg.approval_template_ids if row.name]
            stg.approval_roles = ", ".join(titles)
            stg.is_blocking = any(
                row.approval_type == "mandatory" for row in stg.approval_template_ids
            )


class MrpEcoApprovalTemplate(models.Model):
    _name = "mrp.eco.approval.template"
    _description = "Engineering Change Approval Rule"
    _order = "sequence, id"

    def _eligible_reviewer_domain(self):
        plm_grp = self.env.ref("mrp_plm.group_plm_user", raise_if_not_found=False)
        return [("all_group_ids", "in", [plm_grp.id])] if plm_grp else []

    name = fields.Char(required=True, string="Role")
    sequence = fields.Integer(default=10, string="Sequence")
    approval_type = fields.Selection(
        APPROVAL_RULE_CHOICES, default="mandatory", required=True, index=True, string="Rule"
    )
    user_ids = fields.Many2many(
        "res.users", domain=_eligible_reviewer_domain, required=True, string="Users"
    )
    stage_id = fields.Many2one(
        "mrp.eco.stage", ondelete="cascade", required=True, index=True, string="Stage"
    )

    @api.constrains("user_ids", "stage_id")
    def _check_unique_user_stage(self):
        for stg in self.mapped("stage_id"):
            seen_ids = set()
            for rule in stg.approval_template_ids:
                clashes = seen_ids.intersection(rule.user_ids.ids)
                if clashes:
                    person = self.env["res.users"].browse(next(iter(clashes)))
                    raise ValidationError(
                        self.env._(
                            "Reviewer %(person)s can only hold one approval role in %(stg)s.",
                            person=person.name,
                            stg=stg.name,
                        )
                    )
                seen_ids.update(rule.user_ids.ids)


class MrpEcoApproval(models.Model):
    _name = "mrp.eco.approval"
    _description = "Engineering Change Approval Record"
    _order = "approval_date desc, id desc"

    eco_id = fields.Many2one(
        "mrp.eco", ondelete="cascade", required=True, index=True, string="ECO"
    )
    approval_template_id = fields.Many2one(
        "mrp.eco.approval.template", ondelete="cascade", required=True, string="Rule Template"
    )
    name = fields.Char(related="approval_template_id.name", readonly=True, string="Role")
    user_id = fields.Many2one("res.users", string="Approved by")
    required_user_ids = fields.Many2many(
        "res.users",
        related="approval_template_id.user_ids",
        readonly=False,
        string="Requested Users",
    )
    template_stage_id = fields.Many2one(
        "mrp.eco.stage",
        related="approval_template_id.stage_id",
        readonly=True,
        string="Approval Stage",
    )
    eco_stage_id = fields.Many2one(
        "mrp.eco.stage", related="eco_id.stage_id", readonly=True, string="Current ECO Stage"
    )
    status = fields.Selection(
        APPROVAL_OUTCOME_CHOICES, default="none", required=True, index=True, string="Status"
    )
    approval_date = fields.Datetime(string="Approval Date")
    is_closed = fields.Boolean(default=False, string="Closed")
    is_approved = fields.Boolean(
        store=True, compute="_compute_outcome_booleans", string="Approved Flag"
    )
    is_rejected = fields.Boolean(
        store=True, compute="_compute_outcome_booleans", string="Rejected Flag"
    )
    awaiting_my_validation = fields.Boolean(
        search="_search_awaiting_my_validation",
        compute="_compute_awaiting_my_validation",
        string="Awaiting My Validation",
    )

    @api.depends("status", "approval_template_id.approval_type")
    def _compute_outcome_booleans(self):
        for entry in self:
            kind = entry.approval_template_id.approval_type
            entry.is_approved = True if kind != "mandatory" else entry.status == "approved"
            entry.is_rejected = kind == "mandatory" and entry.status == "rejected"

    def _compute_awaiting_my_validation(self):
        actor = self.env.uid
        for entry in self:
            kind = entry.approval_template_id.approval_type
            entry.awaiting_my_validation = (
                not entry.is_closed
                and kind in ("mandatory", "optional")
                and entry.status != "approved"
                and actor in entry.required_user_ids.ids
            )

    @api.model
    def _search_awaiting_my_validation(self, operator, value):
        if operator not in ("=", "!="):
            raise NotImplementedError("Only equality operators are supported")
        positive = bool(value) if operator == "=" else not bool(value)
        clause = [
            ("is_closed", "=", False),
            ("approval_template_id.approval_type", "in", ["mandatory", "optional"]),
            ("status", "!=", "approved"),
            ("required_user_ids", "in", [self.env.uid]),
        ]
        return clause if positive else [("id", "not in", self.search(clause).ids)]
