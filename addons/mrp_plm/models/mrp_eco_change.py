# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models

DIFF_CHANGE_TYPES = [
    ("add", "Add"),
    ("remove", "Remove"),
    ("update", "Update"),
]


class MrpEcoBomChange(models.Model):
    _name = "mrp.eco.bom.change"
    _description = "Engineering Change BoM Delta"

    eco_id = fields.Many2one("mrp.eco", ondelete="cascade", index=True, string="ECO")
    eco_rebase_id = fields.Many2one(
        "mrp.eco", ondelete="cascade", index="btree_not_null", string="Prior ECO Reference"
    )
    rebase_id = fields.Many2one(
        "mrp.eco", ondelete="cascade", index="btree_not_null", string="Live Rebase Reference"
    )
    company_id = fields.Many2one(
        "res.company", related="eco_id.company_id", readonly=True, string="Company"
    )
    change_type = fields.Selection(DIFF_CHANGE_TYPES, required=True, string="Type")
    product_id = fields.Many2one("product.product", required=True, string="Product")
    old_uom_id = fields.Many2one("uom.uom", string="Previous Unit")
    new_uom_id = fields.Many2one("uom.uom", string="New Unit")
    old_product_qty = fields.Float(default=0.0, digits="Product Unit", string="Previous Qty")
    new_product_qty = fields.Float(default=0.0, digits="Product Unit", string="New Qty")
    upd_product_qty = fields.Float(
        store=True, compute="_compute_qty_delta", digits="Product Unit", string="Quantity"
    )
    old_operation_id = fields.Many2one(
        "mrp.routing.workcenter", ondelete="set null", string="Previous Operation"
    )
    new_operation_id = fields.Many2one(
        "mrp.routing.workcenter", ondelete="set null", string="New Operation"
    )
    currency_id = fields.Many2one(
        "res.currency", related="eco_id.company_id.currency_id", readonly=True, string="Currency"
    )
    cost = fields.Monetary(currency_field="currency_id", string="Frozen BoM Cost")
    cost_computed = fields.Monetary(
        compute="_compute_unit_cost_delta", currency_field="currency_id", string="BoM Cost"
    )
    description = fields.Text(
        compute_sudo=True, compute="_compute_delta_notes", string="Description"
    )
    conflict = fields.Boolean(default=False, string="Conflict")
    bom_line_id = fields.Many2one(
        "mrp.bom.line", ondelete="set null", check_company=True, string="BoM Line"
    )
    byproduct_id = fields.Many2one(
        "mrp.bom.byproduct", ondelete="set null", check_company=True, string="By-Product Line"
    )

    @api.depends("old_product_qty", "new_product_qty")
    def _compute_qty_delta(self):
        for row in self:
            row.upd_product_qty = row.new_product_qty - row.old_product_qty

    @api.depends(
        "eco_id.state",
        "eco_id.company_id",
        "cost",
        "product_id",
        "product_id.standard_price",
        "old_product_qty",
        "new_product_qty",
        "old_uom_id",
        "new_uom_id",
    )
    def _compute_unit_cost_delta(self):
        for row in self:
            if row.eco_id and row.eco_id.state == "done":
                row.cost_computed = row.cost
                continue
            item = row.product_id
            if not item:
                row.cost_computed = 0.0
                continue
            co = row.company_id or self.env.company
            ref_uom = item.uom_id
            prev_uom = row.old_uom_id or ref_uom
            curr_uom = row.new_uom_id or ref_uom
            prev_base = (
                prev_uom._compute_quantity(row.old_product_qty, ref_uom, round=False)
                if row.old_product_qty
                else 0.0
            )
            curr_base = (
                curr_uom._compute_quantity(row.new_product_qty, ref_uom, round=False)
                if row.new_product_qty
                else 0.0
            )
            price = item.with_company(co).standard_price
            net_val = (curr_base - prev_base) * price
            curr = row.currency_id or co.currency_id
            row.cost_computed = curr.round(net_val) if curr else net_val

    @api.depends(
        "change_type",
        "old_operation_id",
        "new_operation_id",
        "old_uom_id",
        "new_uom_id",
        "byproduct_id",
    )
    def _compute_delta_notes(self):
        for row in self:
            if row.change_type != "update":
                row.description = False
                continue
            parts = []
            prev_op = row.old_operation_id.name or ""
            next_op = row.new_operation_id.name or ""
            if prev_op != next_op:
                prefix = "Produced in Operation" if row.byproduct_id else "Consumed in Operation"
                parts.append(
                    self.env._("%(p)s: %(a)s -> %(b)s", p=prefix, a=prev_op, b=next_op)
                )
            if row.old_uom_id and row.new_uom_id and row.old_uom_id != row.new_uom_id:
                parts.append(
                    self.env._(
                        "Unit: %(a)s -> %(b)s",
                        a=row.old_uom_id.name,
                        b=row.new_uom_id.name,
                    )
                )
            row.description = "\n".join(parts) if parts else False


class MrpEcoRoutingChange(models.Model):
    _name = "mrp.eco.routing.change"
    _description = "Engineering Change Routing Delta"

    eco_id = fields.Many2one(
        "mrp.eco", ondelete="cascade", required=True, index=True, string="ECO"
    )
    change_type = fields.Selection(DIFF_CHANGE_TYPES, required=True, string="Type")
    workcenter_id = fields.Many2one("mrp.workcenter", string="Work Center")
    operation_id = fields.Many2one(
        "mrp.routing.workcenter", ondelete="cascade", string="Operation"
    )
    old_operation_id = fields.Many2one(
        "mrp.routing.workcenter", ondelete="set null", string="Previous Operation"
    )
    operation_name = fields.Char(
        related="operation_id.name", readonly=True, string="Operation Name"
    )
    upd_time_mode = fields.Char(string="Duration Mode")
    upd_time_mode_batch = fields.Integer(string="Batch Delta")
    upd_time_cycle_manual = fields.Float(string="Manual Duration Delta")
    description = fields.Text(compute="_compute_op_notes", string="Description")
    description_reference = fields.Reference(
        [], compute="_compute_description_reference", string="Bridge Reference"
    )
    currency_id = fields.Many2one(
        "res.currency", related="eco_id.company_id.currency_id", readonly=True, string="Currency"
    )
    cost = fields.Monetary(currency_field="currency_id", string="Frozen Operation Cost")
    cost_computed = fields.Monetary(
        compute="_compute_op_cost_delta", currency_field="currency_id", string="Operation Cost"
    )

    def _compute_description_reference(self):
        for row in self:
            row.description_reference = False

    @api.depends(
        "change_type",
        "workcenter_id",
        "old_operation_id",
        "old_operation_id.workcenter_id",
        "upd_time_mode",
        "upd_time_mode_batch",
    )
    def _compute_op_notes(self):
        for row in self:
            if row.change_type != "update":
                row.description = False
                continue
            parts = []
            prev_wc = row.old_operation_id.workcenter_id
            if prev_wc and row.workcenter_id and prev_wc != row.workcenter_id:
                parts.append(
                    self.env._(
                        "Work center: %(a)s -> %(b)s", a=prev_wc.name, b=row.workcenter_id.name
                    )
                )
            if row.upd_time_mode:
                parts.append(self.env._("Duration mode: %(m)s", m=row.upd_time_mode))
            if row.upd_time_mode_batch:
                sign = "+" if row.upd_time_mode_batch > 0 else ""
                parts.append(
                    self.env._("Batch count: %(s)s%(d)s", s=sign, d=row.upd_time_mode_batch)
                )
            row.description = "\n".join(parts) if parts else False

    @api.depends(
        "eco_id.state",
        "cost",
        "change_type",
        "operation_id",
        "operation_id.cost",
        "old_operation_id",
        "old_operation_id.cost",
    )
    def _compute_op_cost_delta(self):
        for row in self:
            if row.eco_id and row.eco_id.state == "done":
                row.cost_computed = row.cost
                continue
            if row.change_type == "add":
                diff = row.operation_id.cost if row.operation_id else 0.0
            elif row.change_type == "remove":
                diff = -row.operation_id.cost if row.operation_id else 0.0
            elif row.change_type == "update" and row.old_operation_id:
                after = row.operation_id.cost if row.operation_id else 0.0
                diff = after - row.old_operation_id.cost
            else:
                diff = 0.0
            curr = row.currency_id
            row.cost_computed = curr.round(diff) if curr else diff
