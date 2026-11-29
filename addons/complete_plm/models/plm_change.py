# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError


class CompletePlmChange(models.Model):
    _name = "complete.plm.change"
    _description = "Engineering Change Order"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _rec_name = "display_label"

    code = fields.Char(
        string="Reference",
        required=True,
        copy=False,
        readonly=True,
        default="/",
    )
    title = fields.Char(required=True, tracking=True)
    display_label = fields.Char(compute="_compute_display_label", store=True)
    change_scope = fields.Selection(
        selection=[
            ("bom", "Bill of Materials"),
            ("product", "Product Specification"),
        ],
        default="bom",
        required=True,
        tracking=True,
    )
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Product",
        required=True,
        tracking=True,
        check_company=True,
    )
    source_bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Current BoM",
        domain="[('product_tmpl_id', '=', product_tmpl_id)]",
        tracking=True,
        check_company=True,
    )
    draft_bom_id = fields.Many2one(
        comodel_name="mrp.bom",
        string="Staging BoM Revision",
        readonly=True,
        copy=False,
        check_company=True,
    )
    stage_id = fields.Many2one(
        comodel_name="complete.plm.stage",
        string="Stage",
        default=lambda self: self._default_stage_id(),
        group_expand="_read_group_stage_ids",
        required=True,
        tracking=True,
    )
    revision_state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("in_revision", "In Revision"),
            ("applied", "Applied"),
            ("rejected", "Rejected"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    owner_id = fields.Many2one(
        comodel_name="res.users",
        string="Responsible",
        default=lambda self: self.env.user,
        tracking=True,
    )
    target_date = fields.Date(string="Target Effective Date", tracking=True)
    applied_date = fields.Datetime(string="Applied On", readonly=True, copy=False)
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    rationale = fields.Html(string="Engineering Notes")
    delta_line_ids = fields.One2many(
        comodel_name="complete.plm.bom.delta",
        inverse_name="change_id",
        string="BoM Component Differences",
        readonly=True,
    )
    delta_summary = fields.Char(
        string="Change Summary",
        compute="_compute_delta_summary",
    )

    @api.model
    def _default_stage_id(self):
        return self.env["complete.plm.stage"].search([], order="sequence, id", limit=1)

    @api.model
    def _read_group_stage_ids(self, stages, domain):
        return self.env["complete.plm.stage"].search([], order="sequence, id")

    @api.depends("code", "title")
    def _compute_display_label(self):
        for rec in self:
            if rec.code and rec.code != "/":
                rec.display_label = f"[{rec.code}] {rec.title}"
            else:
                rec.display_label = rec.title

    @api.depends("delta_line_ids.change_kind")
    def _compute_delta_summary(self):
        for rec in self:
            added = len(rec.delta_line_ids.filtered(lambda d: d.change_kind == "added"))
            removed = len(rec.delta_line_ids.filtered(lambda d: d.change_kind == "removed"))
            updated = len(rec.delta_line_ids.filtered(lambda d: d.change_kind == "updated"))
            rec.delta_summary = self.env._(
                "+%(added)s / -%(removed)s / ~%(updated)s",
                added=added,
                removed=removed,
                updated=updated,
            )

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("code", "/") == "/":
                vals["code"] = seq.next_by_code("complete.plm.change") or "ECO/NEW"
        return super().create(vals_list)

    def action_start_revision(self):
        """Clone the source BoM into an inactive staging revision ready for engineering edits."""
        for rec in self:
            if rec.revision_state != "draft":
                raise UserError(self.env._("Only draft engineering changes can start a revision."))
            vals = {"revision_state": "in_revision"}
            if rec.change_scope == "bom":
                if not rec.source_bom_id:
                    raise UserError(
                        self.env._("Select a Current BoM before starting a BoM revision.")
                    )
                next_rev = (rec.source_bom_id.revision_number or 1) + 1
                base_code = rec.source_bom_id.code or rec.product_tmpl_id.default_code or "BOM"
                staged_bom = rec.source_bom_id.copy(
                    {
                        "active": False,
                        "revision_number": next_rev,
                        "code": f"{base_code}-R{next_rev}",
                    }
                )
                vals["draft_bom_id"] = staged_bom.id
            rec.write(vals)
            rec.action_refresh_delta()
            rec.message_post(
                body=self.env._(
                    "Started engineering revision for %s.",
                    rec.product_tmpl_id.display_name,
                )
            )
        return True

    def action_refresh_delta(self):
        """Recompute component differences between source_bom_id and draft_bom_id."""
        for rec in self:
            if not rec.source_bom_id or not rec.draft_bom_id:
                rec.delta_line_ids = [Command.clear()]
                continue
            source_map = {}
            for line in rec.source_bom_id.bom_line_ids:
                qty, uom = source_map.get(line.product_id.id, (0.0, line.uom_id.id))
                source_map[line.product_id.id] = (qty + line.product_qty, uom)
            draft_map = {}
            for line in rec.draft_bom_id.bom_line_ids:
                qty, uom = draft_map.get(line.product_id.id, (0.0, line.uom_id.id))
                draft_map[line.product_id.id] = (qty + line.product_qty, uom)

            commands = [Command.clear()]
            for prod_id in sorted(set(source_map) | set(draft_map)):
                in_src = prod_id in source_map
                in_dst = prod_id in draft_map
                if in_dst and not in_src:
                    new_qty, uom_id = draft_map[prod_id]
                    commands.append(
                        Command.create(
                            {
                                "product_id": prod_id,
                                "change_kind": "added",
                                "old_qty": 0.0,
                                "new_qty": new_qty,
                                "uom_id": uom_id,
                            }
                        )
                    )
                elif in_src and not in_dst:
                    old_qty, uom_id = source_map[prod_id]
                    commands.append(
                        Command.create(
                            {
                                "product_id": prod_id,
                                "change_kind": "removed",
                                "old_qty": old_qty,
                                "new_qty": 0.0,
                                "uom_id": uom_id,
                            }
                        )
                    )
                else:
                    old_qty, old_uom = source_map[prod_id]
                    new_qty, new_uom = draft_map[prod_id]
                    if old_qty != new_qty or old_uom != new_uom:
                        commands.append(
                            Command.create(
                                {
                                    "product_id": prod_id,
                                    "change_kind": "updated",
                                    "old_qty": old_qty,
                                    "new_qty": new_qty,
                                    "uom_id": new_uom,
                                }
                            )
                        )
            rec.delta_line_ids = commands
        return True

    def action_apply_revision(self):
        """Promote staging BoM to active production and archive superseded BoM."""
        applied_stage = self.env.ref("complete_plm.plm_stage_applied", raise_if_not_found=False)
        for rec in self:
            if rec.revision_state != "in_revision":
                raise UserError(self.env._("Only changes in revision can be applied."))
            if not rec.stage_id.allow_apply:
                raise UserError(
                    self.env._(
                        "Stage '%s' does not allow applying engineering changes. "
                        "Move the change to an approved stage first.",
                        rec.stage_id.name,
                    )
                )
            if rec.stage_id.approval_group_id and not self.env.user.has_group(
                rec.stage_id.approval_group_id.get_external_id().get(
                    rec.stage_id.approval_group_id.id, ""
                )
            ):
                if rec.stage_id.approval_group_id not in self.env.user.all_group_ids:
                    raise AccessError(
                        self.env._(
                            "You are not authorized to apply changes in stage '%s'.",
                            rec.stage_id.name,
                        )
                    )
            rec.action_refresh_delta()
            if rec.change_scope == "bom" and rec.draft_bom_id:
                rec.draft_bom_id.write({"active": True})
                if rec.source_bom_id:
                    rec.source_bom_id.write({"active": False})
            update_vals = {
                "revision_state": "applied",
                "applied_date": fields.Datetime.now(),
            }
            if applied_stage:
                update_vals["stage_id"] = applied_stage.id
            rec.write(update_vals)
            rec.message_post(
                body=self.env._(
                    "Engineering change %s applied (%s).", rec.code, rec.delta_summary
                )
            )
        return True

    def action_reject_revision(self):
        """Reject an open engineering change while keeping the staging BoM archived."""
        rejected_stage = self.env.ref("complete_plm.plm_stage_rejected", raise_if_not_found=False)
        for rec in self:
            if rec.revision_state == "applied":
                raise UserError(self.env._("An applied engineering change cannot be rejected."))
            if rec.draft_bom_id and rec.draft_bom_id.active:
                rec.draft_bom_id.write({"active": False})
            vals = {"revision_state": "rejected"}
            if rejected_stage:
                vals["stage_id"] = rejected_stage.id
            rec.write(vals)
            rec.message_post(body=self.env._("Engineering change %s rejected.", rec.code))
        return True


class CompletePlmBomDelta(models.Model):
    _name = "complete.plm.bom.delta"
    _description = "Engineering Change BoM Component Difference"
    _order = "change_kind, id"

    change_id = fields.Many2one(
        comodel_name="complete.plm.change",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Component",
        required=True,
    )
    change_kind = fields.Selection(
        selection=[
            ("added", "Added"),
            ("removed", "Removed"),
            ("updated", "Quantity Changed"),
        ],
        required=True,
    )
    old_qty = fields.Float(string="Previous Qty", digits="Product Unit")
    new_qty = fields.Float(string="Revised Qty", digits="Product Unit")
    delta_qty = fields.Float(
        string="Difference",
        compute="_compute_delta_qty",
        digits="Product Unit",
    )
    uom_id = fields.Many2one(comodel_name="uom.uom", string="Unit")

    @api.depends("old_qty", "new_qty")
    def _compute_delta_qty(self):
        for line in self:
            line.delta_qty = line.new_qty - line.old_qty
