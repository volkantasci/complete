# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MrpEcoStage(models.Model):
    _name = "mrp.eco.stage"
    _description = "ECO Stage"
    _order = "sequence, id"
    _fold_name = "folded"

    @api.model
    def _default_stage_sequence(self):
        last_stage = self.search([], order="sequence desc, id desc", limit=1)
        return (last_stage.sequence + 1) if last_stage else 1

    name = fields.Char(string="Name", required=True, translate=True)
    sequence = fields.Integer(string="Sequence", default=_default_stage_sequence)
    folded = fields.Boolean(string="Folded in kanban view", default=False)
    allow_apply_change = fields.Boolean(
        string="Allow to apply changes",
        default=False,
        help="Enables applying revision changes while an ECO is in this stage.",
    )
    final_stage = fields.Boolean(
        string="Final Stage",
        default=False,
        help="ECOs automatically move to this stage once their changes have been applied.",
    )
    type_ids = fields.Many2many(
        comodel_name="mrp.eco.type",
        relation="mrp_eco_stage_type_rel",
        column1="stage_id",
        column2="type_id",
        string="Types",
        required=True,
    )
    approval_template_ids = fields.One2many(
        comodel_name="mrp.eco.approval.template",
        inverse_name="stage_id",
        string="Approvals",
    )
    approval_roles = fields.Char(
        string="Approval Roles",
        compute="_compute_approval_summary",
        store=True,
    )
    is_blocking = fields.Boolean(
        string="Blocking Stage",
        compute="_compute_approval_summary",
        store=True,
    )
    legend_normal = fields.Char(
        string="Grey Kanban Label",
        required=True,
        translate=True,
        default="In Progress",
    )
    legend_blocked = fields.Char(
        string="Red Kanban Label",
        required=True,
        translate=True,
        default="Blocked",
    )
    legend_done = fields.Char(
        string="Green Kanban Label",
        required=True,
        translate=True,
        default="Ready",
    )
    description = fields.Text(string="Description")

    @api.depends("approval_template_ids.name", "approval_template_ids.approval_type")
    def _compute_approval_summary(self):
        for stage in self:
            role_names = [tpl.name for tpl in stage.approval_template_ids if tpl.name]
            stage.approval_roles = ", ".join(role_names)
            stage.is_blocking = any(
                tpl.approval_type == "mandatory" for tpl in stage.approval_template_ids
            )


class MrpEcoApprovalTemplate(models.Model):
    _name = "mrp.eco.approval.template"
    _description = "ECO Approval Template"
    _order = "sequence, id"

    def _plm_user_domain(self):
        group = self.env.ref("mrp_plm.group_plm_user", raise_if_not_found=False)
        if not group:
            return []
        return [("all_group_ids", "in", [group.id])]

    name = fields.Char(string="Role", required=True)
    sequence = fields.Integer(string="Sequence", default=10)
    approval_type = fields.Selection(
        selection=[
            ("optional", "Approves, but the approval is optional"),
            ("mandatory", "Is required to approve"),
            ("comment", "Comments only"),
        ],
        string="Approval Type",
        required=True,
        default="mandatory",
        index=True,
    )
    user_ids = fields.Many2many(
        comodel_name="res.users",
        string="Users",
        required=True,
        domain=_plm_user_domain,
    )
    stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage",
        string="Stage",
        required=True,
        index=True,
        ondelete="cascade",
    )

    @api.constrains("user_ids", "stage_id")
    def _check_unique_user_stage(self):
        for stage in self.mapped("stage_id"):
            assigned_users = set()
            for template in stage.approval_template_ids:
                overlap = assigned_users.intersection(template.user_ids.ids)
                if overlap:
                    dup_user = self.env["res.users"].browse(next(iter(overlap)))
                    raise ValidationError(
                        self.env._(
                            "Reviewer %(user)s can only be assigned once on stage %(stage)s.",
                            user=dup_user.name,
                            stage=stage.name,
                        )
                    )
                assigned_users.update(template.user_ids.ids)


class MrpEcoApproval(models.Model):
    _name = "mrp.eco.approval"
    _description = "ECO Approval"
    _order = "approval_date desc, id desc"

    eco_id = fields.Many2one(
        comodel_name="mrp.eco",
        string="ECO",
        required=True,
        index=True,
        ondelete="cascade",
    )
    approval_template_id = fields.Many2one(
        comodel_name="mrp.eco.approval.template",
        string="Approval Template",
        required=True,
        ondelete="cascade",
    )
    name = fields.Char(
        string="Role",
        related="approval_template_id.name",
        readonly=True,
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Approved by",
    )
    required_user_ids = fields.Many2many(
        comodel_name="res.users",
        string="Requested Users",
        related="approval_template_id.user_ids",
        readonly=False,
    )
    template_stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage",
        string="Approval Stage",
        related="approval_template_id.stage_id",
        readonly=True,
    )
    eco_stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage",
        string="Current ECO Stage",
        related="eco_id.stage_id",
        readonly=True,
    )
    status = fields.Selection(
        selection=[
            ("none", "Not Yet"),
            ("comment", "Commented"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        string="Status",
        required=True,
        default="none",
        index=True,
    )
    approval_date = fields.Datetime(string="Approval Date")
    is_closed = fields.Boolean(string="Closed", default=False)
    is_approved = fields.Boolean(
        string="Approved Flag",
        compute="_compute_approval_flags",
        store=True,
    )
    is_rejected = fields.Boolean(
        string="Rejected Flag",
        compute="_compute_approval_flags",
        store=True,
    )
    awaiting_my_validation = fields.Boolean(
        string="Awaiting My Validation",
        compute="_compute_awaiting_my_validation",
        search="_search_awaiting_my_validation",
    )

    @api.depends("status", "approval_template_id.approval_type")
    def _compute_approval_flags(self):
        for approval in self:
            rule = approval.approval_template_id.approval_type
            if rule == "mandatory":
                approval.is_approved = approval.status == "approved"
                approval.is_rejected = approval.status == "rejected"
            else:
                approval.is_approved = True
                approval.is_rejected = False

    def _compute_awaiting_my_validation(self):
        uid = self.env.uid
        for approval in self:
            rule = approval.approval_template_id.approval_type
            approval.awaiting_my_validation = (
                not approval.is_closed
                and rule in ("mandatory", "optional")
                and approval.status != "approved"
                and uid in approval.required_user_ids.ids
            )

    @api.model
    def _search_awaiting_my_validation(self, operator, value):
        if operator not in ("=", "!="):
            raise NotImplementedError("Unsupported operator for awaiting_my_validation")
        want_true = bool(value) if operator == "=" else not bool(value)
        base_domain = [
            ("is_closed", "=", False),
            ("approval_template_id.approval_type", "in", ["mandatory", "optional"]),
            ("status", "!=", "approved"),
            ("required_user_ids", "in", [self.env.uid]),
        ]
        if want_true:
            return base_domain
        matching_ids = self.search(base_domain).ids
        return [("id", "not in", matching_ids)]
