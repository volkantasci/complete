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


class PlmEcoStage(models.Model):
    _name = "mrp.eco.stage"
    _description = "Engineering Change Stage"
    _order = "sequence, id"
    _fold_name = "folded"

    @api.model
    def _next_stage_sequence(self) -> int:
        trailing = self.search([], order="sequence desc, id desc", limit=1)
        return (trailing.sequence + 1) if trailing else 1

    name = fields.Char(
        string="Name", required=True, translate=True,
    )
    sequence = fields.Integer(
        string="Sequence", default=_next_stage_sequence,
    )
    folded = fields.Boolean(
        string="Folded in kanban view", default=False,
    )
    allow_apply_change = fields.Boolean(
        string="Allow to apply changes", default=False,
        help="Permits activating revision updates when an ECO sits in this stage.",
    )
    final_stage = fields.Boolean(
        string="Final Stage", default=False,
        help="Destination stage assigned automatically once an ECO is applied.",
    )
    type_ids = fields.Many2many(
        comodel_name="mrp.eco.type", relation="mrp_eco_stage_type_rel",
        column1="stage_id", column2="type_id",
        string="Types", required=True,
    )
    approval_template_ids = fields.One2many(
        comodel_name="mrp.eco.approval.template", inverse_name="stage_id",
        string="Approvals",
    )
    approval_roles = fields.Char(
        string="Approval Roles", compute="_compute_stage_approval_meta", store=True,
    )
    is_blocking = fields.Boolean(
        string="Blocking Stage", compute="_compute_stage_approval_meta", store=True,
    )
    legend_normal = fields.Char(
        string="Grey Kanban Label", default="In Progress", required=True, translate=True,
    )
    legend_blocked = fields.Char(
        string="Red Kanban Label", default="Blocked", required=True, translate=True,
    )
    legend_done = fields.Char(
        string="Green Kanban Label", default="Ready", required=True, translate=True,
    )
    description = fields.Text(
        string="Stage Guidance", translate=False,
    )

    @api.depends("approval_template_ids.name", "approval_template_ids.approval_type")
    def _compute_stage_approval_meta(self) -> None:
        for stg in self:
            titles = [row.name for row in stg.approval_template_ids if row.name]
            stg.approval_roles = ", ".join(titles)
            stg.is_blocking = any(
                row.approval_type == "mandatory" for row in stg.approval_template_ids
            )


class PlmEcoApprovalTemplate(models.Model):
    _name = "mrp.eco.approval.template"
    _description = "Engineering Change Approval Rule"
    _order = "sequence, id"

    def _eligible_reviewer_domain(self) -> list:
        plm_grp = self.env.ref("mrp_plm.group_plm_user", raise_if_not_found=False)
        return [("all_group_ids", "in", [plm_grp.id])] if plm_grp else []

    name = fields.Char(
        string="Role", required=True,
    )
    sequence = fields.Integer(
        string="Sequence", default=10,
    )
    approval_type = fields.Selection(
        selection=APPROVAL_RULE_CHOICES, string="Rule",
        default="mandatory", required=True, index=True,
    )
    user_ids = fields.Many2many(
        comodel_name="res.users", string="Users",
        domain=_eligible_reviewer_domain, required=True,
    )
    stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage", string="Stage",
        ondelete="cascade", required=True, index=True,
    )

    @api.constrains("user_ids", "stage_id")
    def _check_unique_user_stage(self) -> None:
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


class PlmEcoApproval(models.Model):
    _name = "mrp.eco.approval"
    _description = "Engineering Change Approval Record"
    _order = "approval_date desc, id desc"

    eco_id = fields.Many2one(
        comodel_name="mrp.eco", string="ECO",
        ondelete="cascade", required=True, index=True,
    )
    approval_template_id = fields.Many2one(
        comodel_name="mrp.eco.approval.template", string="Rule Template",
        ondelete="cascade", required=True,
    )
    name = fields.Char(
        string="Role", related="approval_template_id.name", readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users", string="Approved by",
    )
    required_user_ids = fields.Many2many(
        comodel_name="res.users", string="Requested Users",
        related="approval_template_id.user_ids", readonly=False,
    )
    template_stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage", string="Approval Stage",
        related="approval_template_id.stage_id", readonly=True,
    )
    eco_stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage", string="Current ECO Stage",
        related="eco_id.stage_id", readonly=True,
    )
    status = fields.Selection(
        selection=APPROVAL_OUTCOME_CHOICES, string="Status",
        default="none", required=True, index=True,
    )
    approval_date = fields.Datetime(
        string="Approval Date", readonly=False,
    )
    is_closed = fields.Boolean(
        string="Closed", default=False,
    )
    is_approved = fields.Boolean(
        string="Approved Flag", compute="_compute_outcome_booleans", store=True,
    )
    is_rejected = fields.Boolean(
        string="Rejected Flag", compute="_compute_outcome_booleans", store=True,
    )
    awaiting_my_validation = fields.Boolean(
        string="Awaiting My Validation",
        compute="_compute_awaiting_my_validation",
        search="_search_awaiting_my_validation",
    )

    @api.depends("status", "approval_template_id.approval_type")
    def _compute_outcome_booleans(self) -> None:
        for entry in self:
            kind = entry.approval_template_id.approval_type
            entry.is_approved = True if kind != "mandatory" else entry.status == "approved"
            entry.is_rejected = kind == "mandatory" and entry.status == "rejected"

    def _compute_awaiting_my_validation(self) -> None:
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
    def _search_awaiting_my_validation(self, operator: str, value: object) -> list:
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
