# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from collections import defaultdict, deque
from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


def _pair_sequences_fifo(baseline_records, revision_records, key_fn):
    """Pair baseline and revision records sequentially by matching key."""
    base_buckets = defaultdict(deque)
    for rec in baseline_records:
        base_buckets[key_fn(rec)].append(rec)

    matched = []
    added = []
    for rev in revision_records:
        bucket = base_buckets.get(key_fn(rev))
        if bucket:
            matched.append((bucket.popleft(), rev))
        else:
            added.append(rev)

    removed = []
    for bucket in base_buckets.values():
        removed.extend(bucket)
    return matched, added, removed


class MrpEco(models.Model):
    _name = "mrp.eco"
    _description = "Engineering Change Order (ECO)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "priority desc, id desc"

    @api.model
    def _default_type_id(self):
        return self.env["mrp.eco.type"].search([], limit=1)

    @api.model
    def _default_stage_id(self):
        type_id = self.env.context.get("default_type_id")
        if not type_id:
            eco_type = self._default_type_id()
            type_id = eco_type.id if eco_type else False
        if type_id:
            stage = self.env["mrp.eco.stage"].search(
                [("type_ids", "in", [type_id])],
                order="sequence, id",
                limit=1,
            )
            if stage:
                return stage
        return self.env["mrp.eco.stage"].search([], order="sequence, id", limit=1)

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        search_domain = []
        default_type = self.env.context.get("default_type_id")
        if default_type:
            search_domain = [("type_ids", "in", [default_type])]
        else:
            for item in domain or []:
                if (
                    isinstance(item, (list, tuple))
                    and len(item) == 3
                    and item[0] == "type_id"
                    and item[1] in ("=", "in")
                ):
                    val = item[2]
                    if isinstance(val, int):
                        search_domain = [("type_ids", "in", [val])]
                    elif isinstance(val, list) and val and all(isinstance(v, int) for v in val):
                        search_domain = [("type_ids", "in", val)]
                    break
        return stages.search(search_domain, order=stages._order)

    name = fields.Char(string="Reference", required=True, copy=False)
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        tracking=True,
        check_company=True,
    )
    type_id = fields.Many2one(
        comodel_name="mrp.eco.type",
        string="ECO Type",
        required=True,
        default=_default_type_id,
    )
    stage_id = fields.Many2one(
        comodel_name="mrp.eco.stage",
        string="Stage",
        ondelete="restrict",
        copy=False,
        tracking=True,
        domain="[('type_ids', 'in', type_id)]",
        group_expand="_read_group_stage_ids",
        default=_default_stage_id,
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        default=lambda self: self.env.company,
    )
    tag_ids = fields.Many2many(
        comodel_name="mrp.eco.tag",
        string="Tags",
    )
    priority = fields.Selection(
        selection=[("0", "Normal"), ("1", "High")],
        string="Priority",
        default="0",
        tracking=True,
        index=True,
    )
    note = fields.Html(string="Note")
    effectivity_date = fields.Datetime(
        string="Effective Date",
        tracking=True,
        help="Planned target timestamp for this ECO, used for scheduling visibility only.",
    )
    approval_ids = fields.One2many(
        comodel_name="mrp.eco.approval",
        inverse_name="eco_id",
        string="Approvals",
    )
    state = fields.Selection(
        selection=[
            ("confirmed", "To Do"),
            ("progress", "In Progress"),
            ("rebase", "Rebase"),
            ("conflict", "Conflict"),
            ("done", "Done"),
        ],
        string="State",
        required=True,
        readonly=True,
        copy=False,
        index=True,
        default="confirmed",
    )
    user_can_approve = fields.Boolean(
        string="Current User Can Approve",
        compute="_compute_user_approval_actions",
    )
    user_can_reject = fields.Boolean(
        string="Current User Can Reject",
        compute="_compute_user_approval_actions",
    )
    kanban_state = fields.Selection(
        selection=[
            ("normal", "In Progress"),
            ("done", "Ready"),
            ("blocked", "Blocked"),
        ],
        string="Kanban State",
        copy=False,
        compute="_compute_kanban_state",
        store=True,
        readonly=False,
    )
    legend_normal = fields.Char(
        string="Stage Normal Tooltip",
        related="stage_id.legend_normal",
        related_sudo=False,
        readonly=True,
    )
    legend_blocked = fields.Char(
        string="Stage Blocked Tooltip",
        related="stage_id.legend_blocked",
        related_sudo=False,
        readonly=True,
    )
    legend_done = fields.Char(
        string="Stage Done Tooltip",
        related="stage_id.legend_done",
        related_sudo=False,
        readonly=True,
    )
    kanban_state_label = fields.Char(
        string="Kanban State Label",
        compute="_compute_kanban_state_label",
        tracking=True,
    )
    allow_change_kanban_state = fields.Boolean(
        string="Allow Manual State Toggle",
        compute="_compute_stage_permissions",
    )
    allow_change_stage = fields.Boolean(
        string="Allow Forward Stage Move",
        compute="_compute_stage_permissions",
    )
    allow_apply_change = fields.Boolean(
        string="Allow Apply Changes",
        compute="_compute_stage_permissions",
    )
    show_eco_type = fields.Boolean(
        string="Show ECO Type Selector",
        compute="_compute_show_eco_type",
    )
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Product",
        check_company=True,
        index="btree_not_null",
    )
    production_id = fields.Many2one(
        comodel_name="mrp.production",
        string="Manufacturing Order",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Bill of Materials",
        check_company=True,
    )
    bom_id_domain = fields.Char(
        string="BoM Selection Domain",
        compute="_compute_bom_id_domain",
    )
    new_bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Draft Revision BoM",
        copy=False,
        index="btree_not_null",
    )
    new_bom_revision = fields.Integer(
        string="Revision Version",
        related="new_bom_id.version",
        readonly=False,
    )
    current_bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Latest Active BoM",
    )
    bom_change_ids = fields.One2many(
        comodel_name="mrp.eco.bom.change",
        inverse_name="eco_id",
        string="BoM Changes",
        compute="_compute_bom_change_ids",
        store=True,
    )
    bom_change_ids_on_line = fields.One2many(
        comodel_name="mrp.eco.bom.change",
        inverse_name="eco_id",
        string="Component Changes",
        compute="_compute_split_bom_changes",
        domain=[("bom_line_id", "!=", False)],
    )
    bom_change_ids_on_byproduct = fields.One2many(
        comodel_name="mrp.eco.bom.change",
        inverse_name="eco_id",
        string="By-Product Changes",
        compute="_compute_split_bom_changes",
        domain=[("byproduct_id", "!=", False)],
    )
    bom_rebase_ids = fields.One2many(
        comodel_name="mrp.eco.bom.change",
        inverse_name="rebase_id",
        string="Component Rebase",
    )
    previous_change_ids = fields.One2many(
        comodel_name="mrp.eco.bom.change",
        inverse_name="eco_rebase_id",
        string="Previous Eco Component Changes",
        compute="_compute_previous_change_ids",
        store=True,
    )
    routing_change_ids = fields.One2many(
        comodel_name="mrp.eco.routing.change",
        inverse_name="eco_id",
        string="Routing Changes",
        compute="_compute_routing_change_ids",
        store=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="company_id.currency_id",
        readonly=True,
    )
    total_cost = fields.Monetary(
        string="Total Cost",
        currency_field="currency_id",
        compute="_compute_total_cost",
    )
    used_in_count = fields.Integer(
        string="Used In Count",
        compute="_compute_used_in_count",
    )
    document_ids = fields.One2many(
        comodel_name="product.document",
        inverse_name="res_id",
        string="Documents",
        domain=[("res_model", "=", "mrp.eco")],
    )
    document_count = fields.Integer(
        string="Documents Count",
        compute="_compute_document_count",
    )
    displayed_image_id = fields.Many2one(
        comodel_name="product.document",
        string="Cover Image",
        domain=(
            "[('res_model', '=', 'mrp.eco'), ('res_id', '=', id),"
            " ('mimetype', 'ilike', 'image')]"
        ),
    )
    displayed_image_attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        string="Cover Attachment",
        related="displayed_image_id.ir_attachment_id",
        readonly=False,
    )
    color = fields.Integer(string="Color Index")
    active = fields.Boolean(string="Active", default=True)

    # ------------------------------------------------------------------
    # Onchange & Compute helpers
    # ------------------------------------------------------------------

    @api.onchange("type_id")
    def _onchange_type_id(self):
        for eco in self:
            if eco.type_id:
                first_stage = self.env["mrp.eco.stage"].search(
                    [("type_ids", "in", [eco.type_id.id])],
                    order="sequence, id",
                    limit=1,
                )
                if first_stage and eco.stage_id not in eco.type_id.stage_ids:
                    eco.stage_id = first_stage

    @api.onchange("product_tmpl_id")
    def _onchange_product_tmpl_id(self):
        for eco in self:
            if eco.product_tmpl_id and not eco.bom_id:
                matching_bom = self.env["mrp.bom"].search(
                    [
                        ("product_tmpl_id", "=", eco.product_tmpl_id.id),
                        ("company_id", "in", [eco.company_id.id, False]),
                    ],
                    limit=1,
                )
                if matching_bom:
                    eco.bom_id = matching_bom

    @api.onchange("bom_id")
    def _onchange_bom_id(self):
        for eco in self:
            if eco.bom_id and not eco.product_tmpl_id:
                eco.product_tmpl_id = eco.bom_id.product_tmpl_id

    def _compute_show_eco_type(self):
        has_multiple = self.env["mrp.eco.type"].search_count([]) > 1
        for eco in self:
            eco.show_eco_type = has_multiple

    @api.depends("product_tmpl_id", "company_id")
    def _compute_bom_id_domain(self):
        bom_model = self.env["mrp.bom"]
        for eco in self:
            domain = []
            if eco.product_tmpl_id:
                own_count = bom_model.search_count(
                    [("product_tmpl_id", "=", eco.product_tmpl_id.id)]
                )
                if own_count:
                    domain = [("product_tmpl_id", "=", eco.product_tmpl_id.id)]
            eco.bom_id_domain = json.dumps(domain)

    @api.depends("stage_id", "approval_ids.status", "approval_ids.is_closed", "state", "active")
    def _compute_user_approval_actions(self):
        uid = self.env.uid
        for eco in self:
            if eco.state == "done" or not eco.active or not eco.stage_id:
                eco.user_can_approve = False
                eco.user_can_reject = False
                continue
            can_approve = False
            can_reject = False
            open_stage_approvals = eco.approval_ids.filtered(
                lambda a, st=eco.stage_id: not a.is_closed and a.template_stage_id == st
            )
            for tpl in eco.stage_id.approval_template_ids:
                if tpl.approval_type not in ("mandatory", "optional"):
                    continue
                if uid not in tpl.user_ids.ids:
                    continue
                matching = open_stage_approvals.filtered(
                    lambda a, t=tpl: a.approval_template_id == t
                )
                latest = matching[:1]
                if not latest or latest.status != "approved":
                    can_approve = True
                if not latest or latest.status != "rejected":
                    can_reject = True
            eco.user_can_approve = can_approve
            eco.user_can_reject = can_reject

    @api.depends(
        "stage_id",
        "approval_ids.is_approved",
        "approval_ids.is_rejected",
        "approval_ids.is_closed",
        "approval_ids.status",
    )
    def _compute_kanban_state(self):
        for eco in self:
            open_approvals = eco.approval_ids.filtered(
                lambda a, st=eco.stage_id: not a.is_closed and a.template_stage_id == st
            )
            if not open_approvals:
                eco.kanban_state = "normal"
            elif any(a.is_rejected for a in open_approvals):
                eco.kanban_state = "blocked"
            elif all(a.is_approved for a in open_approvals):
                eco.kanban_state = "done"
            else:
                eco.kanban_state = "normal"

    @api.depends("kanban_state", "legend_normal", "legend_blocked", "legend_done")
    def _compute_kanban_state_label(self):
        for eco in self:
            if eco.kanban_state == "done":
                eco.kanban_state_label = eco.legend_done
            elif eco.kanban_state == "blocked":
                eco.kanban_state_label = eco.legend_blocked
            else:
                eco.kanban_state_label = eco.legend_normal

    @api.depends(
        "stage_id",
        "stage_id.approval_template_ids",
        "stage_id.allow_apply_change",
        "kanban_state",
        "state",
    )
    def _compute_stage_permissions(self):
        for eco in self:
            has_templates = bool(eco.stage_id.approval_template_ids)
            eco.allow_change_kanban_state = not has_templates
            if has_templates:
                eco.allow_change_stage = eco.kanban_state == "done"
            else:
                eco.allow_change_stage = eco.kanban_state in ("normal", "done")
            eco.allow_apply_change = bool(
                eco.stage_id.allow_apply_change and eco.state in ("confirmed", "progress")
            )

    def _compute_document_count(self):
        doc_model = self.env["product.document"].sudo()
        counts = dict(
            doc_model._read_group(
                domain=[("res_model", "=", "mrp.eco"), ("res_id", "in", self.ids)],
                groupby=["res_id"],
                aggregates=["__count"],
            )
        )
        for eco in self:
            eco.document_count = counts.get(eco.id, 0)

    def _collect_parent_assemblies(self):
        """Breadth-first traversal returning (parent_product_templates, parent_boms)."""
        self.ensure_one()
        if not self.product_tmpl_id:
            return self.env["product.template"], self.env["mrp.bom"]
        bom_line_model = self.env["mrp.bom.line"]
        visited_tmpl_ids = {self.product_tmpl_id.id}
        frontier = {self.product_tmpl_id.id}
        found_tmpl_ids = set()
        found_bom_ids = set()

        while frontier:
            consuming_lines = bom_line_model.search(
                [
                    ("product_id.product_tmpl_id", "in", list(frontier)),
                    ("bom_id.active", "=", True),
                ]
            )
            next_frontier = set()
            for line in consuming_lines:
                parent_bom = line.bom_id
                parent_tmpl = parent_bom.product_tmpl_id
                if parent_bom:
                    found_bom_ids.add(parent_bom.id)
                if parent_tmpl and parent_tmpl.id not in visited_tmpl_ids:
                    visited_tmpl_ids.add(parent_tmpl.id)
                    found_tmpl_ids.add(parent_tmpl.id)
                    next_frontier.add(parent_tmpl.id)
            frontier = next_frontier

        return (
            self.env["product.template"].browse(sorted(found_tmpl_ids)),
            self.env["mrp.bom"].browse(sorted(found_bom_ids)),
        )

    @api.depends("product_tmpl_id")
    def _compute_used_in_count(self):
        for eco in self:
            if not eco.product_tmpl_id:
                eco.used_in_count = 0
                continue
            parent_tmpls, _parent_boms = eco._collect_parent_assemblies()
            eco.used_in_count = len(parent_tmpls)

    @api.depends("bom_change_ids", "bom_change_ids.bom_line_id", "bom_change_ids.byproduct_id")
    def _compute_split_bom_changes(self):
        for eco in self:
            eco.bom_change_ids_on_line = eco.bom_change_ids.filtered("bom_line_id")
            eco.bom_change_ids_on_byproduct = eco.bom_change_ids.filtered("byproduct_id")

    @api.depends(
        "bom_change_ids.cost_computed",
        "bom_change_ids.bom_line_id",
        "routing_change_ids.cost_computed",
    )
    def _compute_total_cost(self):
        for eco in self:
            comp_delta = sum(eco.bom_change_ids_on_line.mapped("cost_computed"))
            op_delta = sum(eco.routing_change_ids.mapped("cost_computed"))
            eco.total_cost = comp_delta + op_delta

    # ------------------------------------------------------------------
    # Diff Calculation Helpers
    # ------------------------------------------------------------------

    def _effective_qty_rounding(self, uom=None):
        unit_precision = self.env["decimal.precision"].precision_get("Product Unit")
        precision_step = 10.0 ** (-unit_precision) if unit_precision > 0 else 1.0
        uom_step = getattr(uom, "rounding", 0.0) if uom else 0.0
        return min(uom_step, precision_step) if uom_step else precision_step

    def _get_difference_bom_lines(self, old_bom, new_bom):
        """Return Command list for mrp.eco.bom.change comparing old_bom -> new_bom."""
        commands = [Command.clear()]
        if not old_bom or not new_bom:
            return commands

        def _build_section(old_recs, new_recs, link_field):
            matched, added, removed = _pair_sequences_fifo(
                old_recs, new_recs, lambda rec: rec._get_sync_values()
            )
            section_cmds = []
            for old_rec, new_rec in matched:
                old_op = old_rec.operation_id
                new_op = new_rec.operation_id
                uom_changed = old_rec.uom_id != new_rec.uom_id
                op_changed = (old_op.name or "") != (new_op.name or "")
                rounding = self._effective_qty_rounding(new_rec.uom_id)
                qty_changed = (
                    float_compare(
                        old_rec.product_qty,
                        new_rec.product_qty,
                        precision_rounding=rounding,
                    )
                    != 0
                )
                if uom_changed or op_changed or qty_changed:
                    section_cmds.append(
                        Command.create(
                            {
                                "change_type": "update",
                                "product_id": new_rec.product_id.id,
                                "old_product_qty": old_rec.product_qty,
                                "new_product_qty": new_rec.product_qty,
                                "old_uom_id": old_rec.uom_id.id,
                                "new_uom_id": new_rec.uom_id.id,
                                "old_operation_id": old_op.id or False,
                                "new_operation_id": new_op.id or False,
                                link_field: new_rec.id,
                            }
                        )
                    )
            for new_rec in added:
                section_cmds.append(
                    Command.create(
                        {
                            "change_type": "add",
                            "product_id": new_rec.product_id.id,
                            "old_product_qty": 0.0,
                            "new_product_qty": new_rec.product_qty,
                            "old_uom_id": False,
                            "new_uom_id": new_rec.uom_id.id,
                            "old_operation_id": False,
                            "new_operation_id": new_rec.operation_id.id or False,
                            link_field: new_rec.id,
                        }
                    )
                )
            for old_rec in removed:
                section_cmds.append(
                    Command.create(
                        {
                            "change_type": "remove",
                            "product_id": old_rec.product_id.id,
                            "old_product_qty": old_rec.product_qty,
                            "new_product_qty": 0.0,
                            "old_uom_id": old_rec.uom_id.id,
                            "new_uom_id": False,
                            "old_operation_id": old_rec.operation_id.id or False,
                            "new_operation_id": False,
                            link_field: old_rec.id,
                        }
                    )
                )
            return section_cmds

        commands.extend(_build_section(old_bom.bom_line_ids, new_bom.bom_line_ids, "bom_line_id"))
        commands.extend(
            _build_section(old_bom.byproduct_ids, new_bom.byproduct_ids, "byproduct_id")
        )
        return commands

    def _prepare_detailed_change_commands(self, old_bom, new_bom):
        """Extensibility hook for downstream shop-floor/quality bridge modules."""
        return []

    @api.depends(
        "state",
        "bom_id",
        "new_bom_id",
        "bom_id.bom_line_ids",
        "bom_id.bom_line_ids.product_id",
        "bom_id.bom_line_ids.product_qty",
        "bom_id.bom_line_ids.uom_id",
        "bom_id.bom_line_ids.operation_id",
        "bom_id.bom_line_ids.operation_id.name",
        "bom_id.bom_line_ids.bom_product_template_attribute_value_ids",
        "new_bom_id.bom_line_ids",
        "new_bom_id.bom_line_ids.product_id",
        "new_bom_id.bom_line_ids.product_qty",
        "new_bom_id.bom_line_ids.uom_id",
        "new_bom_id.bom_line_ids.operation_id",
        "new_bom_id.bom_line_ids.operation_id.name",
        "new_bom_id.bom_line_ids.bom_product_template_attribute_value_ids",
        "bom_id.byproduct_ids",
        "bom_id.byproduct_ids.product_id",
        "bom_id.byproduct_ids.product_qty",
        "bom_id.byproduct_ids.uom_id",
        "bom_id.byproduct_ids.operation_id",
        "bom_id.byproduct_ids.operation_id.name",
        "bom_id.byproduct_ids.bom_product_template_attribute_value_ids",
        "new_bom_id.byproduct_ids",
        "new_bom_id.byproduct_ids.product_id",
        "new_bom_id.byproduct_ids.product_qty",
        "new_bom_id.byproduct_ids.uom_id",
        "new_bom_id.byproduct_ids.operation_id",
        "new_bom_id.byproduct_ids.operation_id.name",
        "new_bom_id.byproduct_ids.bom_product_template_attribute_value_ids",
    )
    def _compute_bom_change_ids(self):
        for eco in self:
            if eco.state == "done":
                continue
            if eco.bom_id and eco.new_bom_id:
                eco.bom_change_ids = eco._get_difference_bom_lines(eco.bom_id, eco.new_bom_id)
            else:
                eco.bom_change_ids = [Command.clear()]

    @api.depends(
        "bom_id",
        "current_bom_id",
        "bom_id.bom_line_ids.product_id",
        "bom_id.bom_line_ids.product_qty",
        "bom_id.bom_line_ids.uom_id",
        "bom_id.bom_line_ids.operation_id",
        "current_bom_id.bom_line_ids.product_id",
        "current_bom_id.bom_line_ids.product_qty",
        "current_bom_id.bom_line_ids.uom_id",
        "current_bom_id.bom_line_ids.operation_id",
        "bom_id.byproduct_ids.product_id",
        "bom_id.byproduct_ids.product_qty",
        "bom_id.byproduct_ids.uom_id",
        "current_bom_id.byproduct_ids.product_id",
        "current_bom_id.byproduct_ids.product_qty",
        "current_bom_id.byproduct_ids.uom_id",
    )
    def _compute_previous_change_ids(self):
        for eco in self:
            if eco.bom_id and eco.current_bom_id and eco.bom_id != eco.current_bom_id:
                eco.previous_change_ids = eco._get_difference_bom_lines(
                    eco.bom_id, eco.current_bom_id
                )
            else:
                eco.previous_change_ids = [Command.clear()]

    @api.depends(
        "state",
        "bom_id",
        "new_bom_id",
        "bom_id.operation_ids",
        "bom_id.operation_ids.name",
        "bom_id.operation_ids.workcenter_id",
        "bom_id.operation_ids.time_mode",
        "bom_id.operation_ids.time_mode_batch",
        "bom_id.operation_ids.time_cycle_manual",
        "bom_id.operation_ids.bom_product_template_attribute_value_ids",
        "new_bom_id.operation_ids",
        "new_bom_id.operation_ids.name",
        "new_bom_id.operation_ids.workcenter_id",
        "new_bom_id.operation_ids.time_mode",
        "new_bom_id.operation_ids.time_mode_batch",
        "new_bom_id.operation_ids.time_cycle_manual",
        "new_bom_id.operation_ids.bom_product_template_attribute_value_ids",
    )
    def _compute_routing_change_ids(self):
        mode_labels = dict(
            self.env["mrp.routing.workcenter"]._fields["time_mode"]._description_selection(self.env)
        )
        for eco in self:
            if eco.state == "done":
                continue
            if eco.state == "confirmed" or not eco.bom_id or not eco.new_bom_id:
                eco.routing_change_ids = [Command.clear()]
                continue

            matched, added, removed = _pair_sequences_fifo(
                eco.bom_id.operation_ids,
                eco.new_bom_id.operation_ids,
                lambda op: op._get_sync_values(),
            )
            commands = [Command.clear()]
            for old_op, new_op in matched:
                wc_changed = old_op.workcenter_id != new_op.workcenter_id
                mode_changed = old_op.time_mode != new_op.time_mode
                batch_changed = old_op.time_mode_batch != new_op.time_mode_batch
                dur_changed = (
                    float_compare(
                        old_op.time_cycle_manual,
                        new_op.time_cycle_manual,
                        precision_digits=2,
                    )
                    != 0
                )
                if wc_changed or mode_changed or batch_changed or dur_changed:
                    mode_text = False
                    if mode_changed:
                        old_lbl = mode_labels.get(old_op.time_mode, old_op.time_mode or "")
                        new_lbl = mode_labels.get(new_op.time_mode, new_op.time_mode or "")
                        mode_text = f"{old_lbl} -> {new_lbl}"
                    commands.append(
                        Command.create(
                            {
                                "change_type": "update",
                                "workcenter_id": new_op.workcenter_id.id,
                                "operation_id": new_op.id,
                                "old_operation_id": old_op.id,
                                "upd_time_mode": mode_text,
                                "upd_time_mode_batch": (
                                    new_op.time_mode_batch - old_op.time_mode_batch
                                    if batch_changed
                                    else 0
                                ),
                                "upd_time_cycle_manual": (
                                    new_op.time_cycle_manual - old_op.time_cycle_manual
                                    if dur_changed
                                    else 0.0
                                ),
                            }
                        )
                    )
            for new_op in added:
                commands.append(
                    Command.create(
                        {
                            "change_type": "add",
                            "workcenter_id": new_op.workcenter_id.id,
                            "operation_id": new_op.id,
                            "upd_time_mode": mode_labels.get(
                                new_op.time_mode, new_op.time_mode or ""
                            ),
                            "upd_time_mode_batch": (
                                new_op.time_mode_batch if new_op.time_mode == "auto" else 0
                            ),
                            "upd_time_cycle_manual": new_op.time_cycle_manual,
                        }
                    )
                )
            for old_op in removed:
                commands.append(
                    Command.create(
                        {
                            "change_type": "remove",
                            "workcenter_id": old_op.workcenter_id.id,
                            "operation_id": old_op.id,
                            "upd_time_cycle_manual": 0.0,
                        }
                    )
                )
            commands.extend(eco._prepare_detailed_change_commands(eco.bom_id, eco.new_bom_id))
            eco.routing_change_ids = commands

    # ------------------------------------------------------------------
    # CRUD & Stage Transition Overrides
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        seq_model = self.env["ir.sequence"]
        prepared = []
        for vals in vals_list:
            item = dict(vals)
            prefix = seq_model.next_by_code("mrp.eco") or "ECO0001"
            raw_title = (item.get("name") or "").strip()
            item["name"] = f"{prefix}: {raw_title}" if raw_title else prefix
            if not item.get("stage_id") and item.get("type_id"):
                stage = self.env["mrp.eco.stage"].search(
                    [("type_ids", "in", [item["type_id"]])],
                    order="sequence, id",
                    limit=1,
                )
                if stage:
                    item["stage_id"] = stage.id
            prepared.append(item)

        records = super().create(prepared)
        records._sync_stage_approvals()
        return records

    def write(self, vals):
        clean_vals = dict(vals)
        if "name" in clean_vals and not (clean_vals.get("name") or "").strip():
            clean_vals.pop("name")

        if "displayed_image_attachment_id" in clean_vals and "displayed_image_id" not in clean_vals:
            att_id = clean_vals.pop("displayed_image_attachment_id")
            if att_id:
                for eco in self:
                    doc = self.env["product.document"].search(
                        [
                            ("res_model", "=", "mrp.eco"),
                            ("res_id", "=", eco.id),
                            ("ir_attachment_id", "=", att_id),
                        ],
                        limit=1,
                    )
                    if not doc:
                        doc = self.env["product.document"].create(
                            {
                                "ir_attachment_id": att_id,
                                "res_model": "mrp.eco",
                                "res_id": eco.id,
                            }
                        )
                    eco.displayed_image_id = doc
            else:
                clean_vals["displayed_image_id"] = False

        if "stage_id" in clean_vals and clean_vals["stage_id"]:
            target_stage = self.env["mrp.eco.stage"].browse(clean_vals["stage_id"])
            if not self.env.context.get("plm_skip_stage_guard"):
                for eco in self:
                    eco._check_stage_transition_allowed(target_stage)
            old_stages = {eco.id: eco.stage_id for eco in self}
            res = super().write(clean_vals)
            moved = self.filtered(lambda e: old_stages.get(e.id) != e.stage_id)
            if moved:
                moved._close_prior_stage_approvals()
                moved._sync_stage_approvals()
            return res

        return super().write(clean_vals)

    def _check_stage_transition_allowed(self, target_stage):
        self.ensure_one()
        current_stage = self.stage_id
        if not current_stage or current_stage == target_stage:
            return
        cur_rank = (current_stage.sequence, current_stage.id)
        tgt_rank = (target_stage.sequence, target_stage.id)
        if tgt_rank <= cur_rank:
            return
        if not self.allow_change_stage:
            raise UserError(
                self.env._(
                    "Cannot advance %(eco)s from %(stage)s until required approvals "
                    "are completed and the ECO is not blocked.",
                    eco=self.name,
                    stage=current_stage.name,
                )
            )
        intermediate_blocking = self.type_id.stage_ids.filtered(
            lambda st: cur_rank < (st.sequence, st.id) < tgt_rank and st.is_blocking
        )
        if intermediate_blocking:
            raise UserError(
                self.env._(
                    "Cannot skip required approval stage(s): %(stages)s.",
                    stages=", ".join(intermediate_blocking.mapped("name")),
                )
            )

    def _close_prior_stage_approvals(self):
        for eco in self:
            open_approvals = eco.approval_ids.filtered(lambda a: not a.is_closed)
            decided = open_approvals.filtered(lambda a: a.status != "none")
            untouched = open_approvals.filtered(lambda a: a.status == "none")
            if decided:
                decided.write({"is_closed": True})
            if untouched:
                untouched.unlink()

    def _sync_stage_approvals(self):
        approval_model = self.env["mrp.eco.approval"]
        deadline = fields.Date.context_today(self) + timedelta(days=5)
        for eco in self:
            if not eco.stage_id:
                continue
            existing_tpl_ids = set(
                eco.approval_ids.filtered(
                    lambda a, st=eco.stage_id: not a.is_closed and a.template_stage_id == st
                ).mapped("approval_template_id").ids
            )
            for tpl in eco.stage_id.approval_template_ids:
                if tpl.id in existing_tpl_ids:
                    continue
                approval_model.create(
                    {
                        "eco_id": eco.id,
                        "approval_template_id": tpl.id,
                        "status": "none",
                    }
                )
                for reviewer in tpl.user_ids:
                    eco.activity_schedule(
                        "mail.mail_activity_data_todo",
                        date_deadline=deadline,
                        summary=self.env._("ECO Approval"),
                        user_id=reviewer.id,
                    )

    # ------------------------------------------------------------------
    # Approval & Chatter Interactions
    # ------------------------------------------------------------------

    def _record_user_decision(self, outcome):
        now = fields.Datetime.now()
        user = self.env.user
        approval_model = self.env["mrp.eco.approval"]
        for eco in self:
            matching_templates = eco.stage_id.approval_template_ids.filtered(
                lambda t: t.approval_type in ("mandatory", "optional")
                and user.id in t.user_ids.ids
            )
            for tpl in matching_templates:
                open_rows = eco.approval_ids.filtered(
                    lambda a, t=tpl, st=eco.stage_id: not a.is_closed
                    and a.template_stage_id == st
                    and a.approval_template_id == t
                )
                pending = open_rows.filtered(lambda a: a.status == "none")[:1]
                if pending:
                    pending.write(
                        {
                            "status": outcome,
                            "user_id": user.id,
                            "approval_date": now,
                        }
                    )
                else:
                    if open_rows:
                        open_rows.write({"is_closed": True})
                    approval_model.create(
                        {
                            "eco_id": eco.id,
                            "approval_template_id": tpl.id,
                            "status": outcome,
                            "user_id": user.id,
                            "approval_date": now,
                        }
                    )
                verb = self.env._("approved") if outcome == "approved" else self.env._("rejected")
                eco.with_context(plm_skip_comment_approval=True).message_post(
                    body=self.env._(
                        "%(role)s — %(user)s %(verb)s this ECO.",
                        role=tpl.name,
                        user=user.name,
                        verb=verb,
                    ),
                    subtype_xmlid="mail.mt_comment",
                )

    def approve(self):
        self._record_user_decision("approved")
        return True

    def reject(self):
        self._record_user_decision("rejected")
        return True

    def message_post(self, **kwargs):
        message = super().message_post(**kwargs)
        if self.env.context.get("plm_skip_comment_approval"):
            return message
        comment_subtype = self.env.ref("mail.mt_comment", raise_if_not_found=False)
        is_comment = bool(
            message
            and (
                (comment_subtype and message.subtype_id == comment_subtype)
                or message.message_type == "comment"
            )
        )
        if is_comment:
            now = fields.Datetime.now()
            uid = self.env.uid
            for eco in self:
                comment_approvals = eco.approval_ids.filtered(
                    lambda a, st=eco.stage_id: not a.is_closed
                    and a.template_stage_id == st
                    and a.approval_template_id.approval_type == "comment"
                    and a.status == "none"
                    and uid in a.required_user_ids.ids
                )
                if comment_approvals:
                    comment_approvals.write(
                        {
                            "status": "comment",
                            "user_id": uid,
                            "approval_date": now,
                        }
                    )
        return message

    # ------------------------------------------------------------------
    # Lifecycle Actions: Revision, Rebase, Conflict, Apply
    # ------------------------------------------------------------------

    def _clone_product_documents_to_eco(self):
        self.ensure_one()
        if not self.product_tmpl_id:
            return
        doc_model = self.env["product.document"]
        variant_ids = self.product_tmpl_id.product_variant_ids.ids
        domain = [
            ("active", "=", True),
            "|",
            "&",
            ("res_model", "=", "product.template"),
            ("res_id", "=", self.product_tmpl_id.id),
            "&",
            ("res_model", "=", "product.product"),
            ("res_id", "in", variant_ids or [0]),
        ]
        source_docs = doc_model.search(domain)
        for src in source_docs:
            src.copy(
                {
                    "res_model": "mrp.eco",
                    "res_id": self.id,
                    "origin_attachment_id": src.ir_attachment_id.id,
                }
            )

    def action_new_revision(self):
        for eco in self:
            if not eco.product_tmpl_id:
                raise UserError(
                    self.env._("Select a product before starting an engineering revision.")
                )
            if eco.state != "confirmed":
                continue

            if eco.production_id:
                draft_bom = eco.production_id._create_revision_bom()
                eco.new_bom_id = draft_bom
            elif eco.bom_id:
                copy_defaults = {
                    "active": False,
                    "version": eco.bom_id.version,
                    "previous_bom_id": eco.bom_id.id,
                }
                if eco.bom_id.product_tmpl_id != eco.product_tmpl_id:
                    copy_defaults["product_tmpl_id"] = eco.product_tmpl_id.id
                    if eco.bom_id.product_id:
                        copy_defaults["product_id"] = (
                            eco.product_tmpl_id.product_variant_id.id or False
                        )
                draft_bom = eco.bom_id.with_context(plm_skip_rebase=True).copy(copy_defaults)
                eco.new_bom_id = draft_bom

            eco._clone_product_documents_to_eco()
            eco.state = "progress"
        return True

    def _find_matching_draft_line(self, draft_bom, change):
        if change.byproduct_id:
            return draft_bom.byproduct_ids.filtered(
                lambda bp: bp.product_id == change.product_id
            )[:1]
        return draft_bom.bom_line_ids.filtered(
            lambda ln: ln.product_id == change.product_id
        )[:1]

    def _has_rebase_conflict(self, draft_bom, change):
        target_line = self._find_matching_draft_line(draft_bom, change)
        if change.change_type == "add":
            if target_line:
                rounding = self._effective_qty_rounding(change.new_uom_id or target_line.uom_id)
                same_qty = (
                    float_compare(
                        target_line.product_qty,
                        change.new_product_qty,
                        precision_rounding=rounding,
                    )
                    == 0
                )
                same_uom = target_line.uom_id == change.new_uom_id
                same_op = (target_line.operation_id.name or "") == (
                    change.new_operation_id.name or ""
                )
                return not (same_qty and same_uom and same_op)
            return False

        if change.change_type == "update":
            if not target_line:
                return True
            rounding = self._effective_qty_rounding(change.old_uom_id or target_line.uom_id)
            qty_untouched = (
                float_compare(
                    target_line.product_qty,
                    change.old_product_qty,
                    precision_rounding=rounding,
                )
                == 0
            )
            uom_untouched = not change.old_uom_id or target_line.uom_id == change.old_uom_id
            op_untouched = (target_line.operation_id.name or "") == (
                change.old_operation_id.name or ""
            )
            return not (qty_untouched and uom_untouched and op_untouched)

        # remove
        if not target_line:
            return False
        rounding = self._effective_qty_rounding(change.old_uom_id or target_line.uom_id)
        qty_untouched = (
            float_compare(
                target_line.product_qty,
                change.old_product_qty,
                precision_rounding=rounding,
            )
            == 0
        )
        uom_untouched = not change.old_uom_id or target_line.uom_id == change.old_uom_id
        op_untouched = (target_line.operation_id.name or "") == (
            change.old_operation_id.name or ""
        )
        return not (qty_untouched and uom_untouched and op_untouched)

    def _merge_rebase_change_into_draft(self, draft_bom, change):
        draft_ctx_bom = draft_bom.with_context(plm_skip_rebase=True)
        is_byproduct = bool(change.byproduct_id)
        target_line = self._find_matching_draft_line(draft_ctx_bom, change)

        def _resolve_draft_op(source_op):
            if not source_op:
                return False
            matched = draft_ctx_bom.operation_ids.filtered(lambda o: o.name == source_op.name)[:1]
            return matched.id if matched else False

        if change.change_type == "add":
            if target_line:
                return
            vals = {
                "bom_id": draft_ctx_bom.id,
                "product_id": change.product_id.id,
                "product_qty": change.new_product_qty,
                "uom_id": (change.new_uom_id or change.product_id.uom_id).id,
                "operation_id": _resolve_draft_op(change.new_operation_id),
            }
            if is_byproduct:
                self.env["mrp.bom.byproduct"].with_context(plm_skip_rebase=True).create(vals)
            else:
                self.env["mrp.bom.line"].with_context(plm_skip_rebase=True).create(vals)
            return

        if change.change_type == "update":
            if not target_line:
                return
            uom_changed = (
                change.old_uom_id and change.new_uom_id and change.old_uom_id != change.new_uom_id
            )
            if uom_changed:
                merged_qty = change.new_product_qty
                merged_uom = change.new_uom_id
            else:
                merged_qty = target_line.product_qty + change.upd_product_qty
                merged_uom = target_line.uom_id
            rounding = self._effective_qty_rounding(merged_uom)
            if float_compare(merged_qty, 0.0, precision_rounding=rounding) <= 0:
                target_line.with_context(plm_skip_rebase=True).unlink()
            else:
                write_vals = {
                    "product_qty": merged_qty,
                    "uom_id": merged_uom.id,
                }
                if (change.old_operation_id.name or "") != (change.new_operation_id.name or ""):
                    write_vals["operation_id"] = _resolve_draft_op(change.new_operation_id)
                target_line.with_context(plm_skip_rebase=True).write(write_vals)
            return

        # remove
        if target_line:
            remaining = target_line.product_qty - change.old_product_qty
            rounding = self._effective_qty_rounding(target_line.uom_id)
            if float_compare(remaining, 0.0, precision_rounding=rounding) <= 0:
                target_line.with_context(plm_skip_rebase=True).unlink()
            else:
                target_line.with_context(plm_skip_rebase=True).write({"product_qty": remaining})

    def apply_rebase(self):
        for eco in self:
            pending_changes = eco.bom_rebase_ids | eco.previous_change_ids
            if not eco.new_bom_id:
                if eco.bom_rebase_ids:
                    eco.bom_rebase_ids.unlink()
                if eco.current_bom_id:
                    eco.write({"bom_id": eco.current_bom_id.id, "current_bom_id": False})
                eco.state = "progress"
                continue

            conflicting = pending_changes.filtered(
                lambda ch, e=eco, bom=eco.new_bom_id: e._has_rebase_conflict(bom, ch)
            )
            if conflicting:
                conflicting.write({"conflict": True})
                eco.state = "conflict"
                continue

            for change in pending_changes:
                eco._merge_rebase_change_into_draft(eco.new_bom_id, change)

            if eco.bom_rebase_ids:
                eco.bom_rebase_ids.unlink()
            if eco.current_bom_id:
                latest_bom = eco.current_bom_id
                eco.new_bom_id.with_context(plm_skip_rebase=True).write(
                    {
                        "previous_bom_id": latest_bom.id,
                        "version": latest_bom.version,
                    }
                )
                eco.write({"bom_id": latest_bom.id, "current_bom_id": False})
            eco.state = "progress"
            eco.message_post(
                body=self.env._("Baseline BoM updates were merged into this draft revision.")
            )
        return True

    def conflict_resolve(self):
        for eco in self:
            if eco.current_bom_id and eco.new_bom_id:
                latest_bom = eco.current_bom_id
                eco.new_bom_id.with_context(plm_skip_rebase=True).write(
                    {
                        "previous_bom_id": latest_bom.id,
                        "version": latest_bom.version,
                    }
                )
                eco.write({"bom_id": latest_bom.id, "current_bom_id": False})
            elif eco.current_bom_id:
                eco.write({"bom_id": eco.current_bom_id.id, "current_bom_id": False})
            if eco.bom_rebase_ids:
                eco.bom_rebase_ids.unlink()
            eco.state = "progress"
            eco.message_post(
                body=self.env._(
                    "Conflicts were resolved in favor of this ECO's draft revision."
                )
            )
        return True

    def open_wizard(self):
        self.ensure_one()
        parent_tmpls, parent_boms = self._collect_parent_assemblies()
        wizard = self.env["mrp.eco.update.product.version"].create(
            {
                "eco_id": self.id,
                "product_tmpl_id": self.product_tmpl_id.id or False,
                "bom_id": self.new_bom_id.id or False,
                "used_in_product_tmpl_ids": [Command.set(parent_tmpls.ids)],
                "used_in_bom_ids": [Command.set(parent_boms.ids)],
            }
        )
        return {
            "name": self.env._("Update Versions"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.eco.update.product.version",
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def _set_cost(self):
        for eco in self:
            for line in eco.bom_change_ids:
                line.cost = line.cost_computed
            for rline in eco.routing_change_ids:
                rline.cost = rline.cost_computed

    def _synchronize_documents_to_product(self):
        self.ensure_one()
        if not self.product_tmpl_id:
            return
        doc_model = self.env["product.document"].with_context(active_test=False)
        eco_docs = doc_model.search(
            [("res_model", "=", "mrp.eco"), ("res_id", "=", self.id)]
        )
        for doc in eco_docs:
            origin_att = doc.origin_attachment_id.exists()
            if not doc.active:
                if origin_att:
                    origin_docs = doc_model.search(
                        [("ir_attachment_id", "=", origin_att.id)]
                    )
                    if origin_docs:
                        origin_docs.unlink()
                    elif origin_att.exists():
                        origin_att.unlink()
                continue

            if origin_att and doc.ir_attachment_id.checksum == origin_att.checksum:
                meta_updates = {}
                if origin_att.name != doc.name:
                    meta_updates["name"] = doc.name
                if origin_att.company_id != doc.company_id:
                    meta_updates["company_id"] = doc.company_id.id or False
                if meta_updates:
                    origin_att.write(meta_updates)
            else:
                doc.copy(
                    {
                        "res_model": "product.template",
                        "res_id": self.product_tmpl_id.id,
                        "origin_attachment_id": doc.ir_attachment_id.id,
                    }
                )

    def action_apply(self):
        self._check_company()
        pending_attention = self.env["mrp.eco"]

        for eco in self:
            if eco.state == "done":
                continue
            if eco.state == "rebase":
                eco.apply_rebase()
            if not eco.allow_apply_change:
                pending_attention |= eco
                continue

            if eco.new_bom_id:
                # Recompute diffs right before freezing costs and activating new BoM
                eco.flush_recordset()
                eco._set_cost()
                eco.new_bom_id.apply_new_version()
            else:
                eco._set_cost()

            eco._synchronize_documents_to_product()

            final_stage = eco.type_id.stage_ids.filtered("final_stage")[:1]
            update_vals = {"state": "done"}
            if final_stage and eco.stage_id != final_stage:
                update_vals["stage_id"] = final_stage.id
            eco.with_context(plm_skip_stage_guard=True).write(update_vals)

        if pending_attention:
            action = {
                "name": self.env._("ECOs Requiring Attention"),
                "type": "ir.actions.act_window",
                "res_model": "mrp.eco",
                "target": "current",
            }
            if len(pending_attention) == 1:
                action.update(
                    {
                        "view_mode": "form",
                        "views": [(False, "form")],
                        "res_id": pending_attention.id,
                    }
                )
            else:
                action.update(
                    {
                        "view_mode": "list,form",
                        "views": [(False, "list"), (False, "form")],
                        "domain": [("id", "in", pending_attention.ids)],
                    }
                )
            return action
        return True

    # ------------------------------------------------------------------
    # Smart-Button Window Actions
    # ------------------------------------------------------------------

    def action_see_attachments(self):
        self.ensure_one()
        is_readonly = self.state == "done"
        kanban_xmlid = (
            "mrp_plm.product_document_kanban_plm_readonly"
            if is_readonly
            else "mrp_plm.product_document_kanban_plm"
        )
        kanban_view = self.env.ref(kanban_xmlid)
        form_view = self.env.ref("product.product_document_form")
        search_view = self.env.ref("product.product_document_search")
        return {
            "name": self.env._("Attachments"),
            "type": "ir.actions.act_window",
            "res_model": "product.document",
            "domain": [("res_model", "=", "mrp.eco"), ("res_id", "=", self.id)],
            "view_mode": "kanban,form",
            "views": [(kanban_view.id, "kanban"), (form_view.id, "form")],
            "search_view_id": search_view.id,
            "target": "current",
            "context": {
                "default_res_model": "mrp.eco",
                "default_res_id": self.id,
                "search_default_all": 1,
                "create": not is_readonly,
                "edit": not is_readonly,
                "delete": not is_readonly,
            },
        }

    def open_new_bom(self):
        self.ensure_one()
        return {
            "name": self.env._("Revision BoM"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.bom",
            "res_id": self.new_bom_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
            "context": {
                "from_eco": True,
                "active_test": False,
                "create": False,
                "edit": self.state != "done",
                "delete": False,
            },
        }

    def action_compare_boms(self):
        self.ensure_one()
        bom_ids = [b.id for b in (self.bom_id, self.new_bom_id) if b]
        pivot_view = self.env.ref("mrp.mrp_bom_line_view_pivot")
        list_view = self.env.ref("mrp.mrp_bom_line_view_list")
        return {
            "name": self.env._("BoM Lines"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.bom.line",
            "view_mode": "pivot,list",
            "views": [(pivot_view.id, "pivot"), (list_view.id, "list")],
            "domain": [("bom_id", "in", bom_ids)],
            "context": {"active_test": False},
            "target": "current",
        }

    def action_open_used_in_products(self):
        self.ensure_one()
        parent_tmpls, _parent_boms = self._collect_parent_assemblies()
        used_in_list = self.env.ref("mrp_plm.product_template_tree_view_used_in")
        return {
            "name": self.env._("Products"),
            "type": "ir.actions.act_window",
            "res_model": "product.template",
            "view_mode": "list,kanban,form",
            "views": [(used_in_list.id, "list"), (False, "kanban"), (False, "form")],
            "domain": [("id", "in", parent_tmpls.ids)],
            "target": "current",
        }

    def action_open_production(self):
        self.ensure_one()
        return {
            "name": self.env._("Manufacturing Order"),
            "type": "ir.actions.act_window",
            "res_model": "mrp.production",
            "res_id": self.production_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
