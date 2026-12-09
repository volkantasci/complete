# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MrpEcoBomChange(models.Model):
    _name = "mrp.eco.bom.change"
    _description = "ECO BoM Change"

    eco_id = fields.Many2one(
        comodel_name="mrp.eco",
        string="Engineering Change",
        ondelete="cascade",
        index=True,
    )
    eco_rebase_id = fields.Many2one(
        comodel_name="mrp.eco",
        string="Previous ECO Reference",
        ondelete="cascade",
        index="btree_not_null",
    )
    rebase_id = fields.Many2one(
        comodel_name="mrp.eco",
        string="Live Rebase ECO",
        ondelete="cascade",
        index="btree_not_null",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        related="eco_id.company_id",
        readonly=True,
    )
    change_type = fields.Selection(
        selection=[
            ("add", "Add"),
            ("remove", "Remove"),
            ("update", "Update"),
        ],
        string="Type",
        required=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        required=True,
    )
    old_uom_id = fields.Many2one(comodel_name="uom.uom", string="Previous Unit")
    new_uom_id = fields.Many2one(comodel_name="uom.uom", string="New Unit")
    old_product_qty = fields.Float(
        string="Previous Quantity",
        digits="Product Unit",
        default=0.0,
    )
    new_product_qty = fields.Float(
        string="New Quantity",
        digits="Product Unit",
        default=0.0,
    )
    upd_product_qty = fields.Float(
        string="Quantity",
        digits="Product Unit",
        compute="_compute_upd_product_qty",
        store=True,
    )
    old_operation_id = fields.Many2one(
        comodel_name="mrp.routing.workcenter",
        string="Previous Operation",
        ondelete="set null",
    )
    new_operation_id = fields.Many2one(
        comodel_name="mrp.routing.workcenter",
        string="New Operation",
        ondelete="set null",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="eco_id.company_id.currency_id",
        readonly=True,
    )
    cost = fields.Monetary(
        string="Frozen BoM Cost",
        currency_field="currency_id",
    )
    cost_computed = fields.Monetary(
        string="BoM Cost",
        currency_field="currency_id",
        compute="_compute_cost_computed",
    )
    description = fields.Text(
        string="Description",
        compute="_compute_change_description",
        compute_sudo=True,
    )
    conflict = fields.Boolean(string="Conflict", default=False)
    bom_line_id = fields.Many2one(
        comodel_name="mrp.bom.line",
        string="BoM Line",
        check_company=True,
        ondelete="set null",
    )
    byproduct_id = fields.Many2one(
        comodel_name="mrp.bom.byproduct",
        string="By-Product Line",
        check_company=True,
        ondelete="set null",
    )

    @api.depends("old_product_qty", "new_product_qty")
    def _compute_upd_product_qty(self):
        for line in self:
            line.upd_product_qty = line.new_product_qty - line.old_product_qty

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
    def _compute_cost_computed(self):
        for line in self:
            if line.eco_id and line.eco_id.state == "done":
                line.cost_computed = line.cost
                continue
            product = line.product_id
            if not product:
                line.cost_computed = 0.0
                continue
            company = line.company_id or self.env.company
            base_uom = product.uom_id
            old_uom = line.old_uom_id or base_uom
            new_uom = line.new_uom_id or base_uom
            old_base_qty = (
                old_uom._compute_quantity(line.old_product_qty, base_uom, round=False)
                if line.old_product_qty
                else 0.0
            )
            new_base_qty = (
                new_uom._compute_quantity(line.new_product_qty, base_uom, round=False)
                if line.new_product_qty
                else 0.0
            )
            unit_price = product.with_company(company).standard_price
            raw_delta = (new_base_qty - old_base_qty) * unit_price
            currency = line.currency_id or company.currency_id
            line.cost_computed = currency.round(raw_delta) if currency else raw_delta

    @api.depends(
        "change_type",
        "old_operation_id",
        "new_operation_id",
        "old_uom_id",
        "new_uom_id",
        "byproduct_id",
    )
    def _compute_change_description(self):
        for line in self:
            if line.change_type != "update":
                line.description = False
                continue
            notes = []
            old_op_name = line.old_operation_id.name or ""
            new_op_name = line.new_operation_id.name or ""
            if old_op_name != new_op_name:
                if line.byproduct_id:
                    notes.append(
                        self.env._(
                            "Produced in Operation: %(old)s -> %(new)s",
                            old=old_op_name,
                            new=new_op_name,
                        )
                    )
                else:
                    notes.append(
                        self.env._(
                            "Consumed in Operation: %(old)s -> %(new)s",
                            old=old_op_name,
                            new=new_op_name,
                        )
                    )
            if line.old_uom_id and line.new_uom_id and line.old_uom_id != line.new_uom_id:
                notes.append(
                    self.env._(
                        "Unit: %(old)s -> %(new)s",
                        old=line.old_uom_id.name,
                        new=line.new_uom_id.name,
                    )
                )
            line.description = "\n".join(notes) if notes else False


class MrpEcoRoutingChange(models.Model):
    _name = "mrp.eco.routing.change"
    _description = "ECO Routing Change"

    eco_id = fields.Many2one(
        comodel_name="mrp.eco",
        string="Engineering Change",
        required=True,
        index=True,
        ondelete="cascade",
    )
    change_type = fields.Selection(
        selection=[
            ("add", "Add"),
            ("remove", "Remove"),
            ("update", "Update"),
        ],
        string="Type",
        required=True,
    )
    workcenter_id = fields.Many2one(
        comodel_name="mrp.workcenter",
        string="Work Center",
    )
    operation_id = fields.Many2one(
        comodel_name="mrp.routing.workcenter",
        string="Operation",
        ondelete="cascade",
    )
    old_operation_id = fields.Many2one(
        comodel_name="mrp.routing.workcenter",
        string="Previous Operation",
        ondelete="set null",
    )
    operation_name = fields.Char(
        string="Operation Name",
        related="operation_id.name",
        readonly=True,
    )
    upd_time_mode = fields.Char(string="Duration Computation Mode")
    upd_time_mode_batch = fields.Integer(string="Batch Size Delta")
    upd_time_cycle_manual = fields.Float(string="Manual Duration Delta")
    description = fields.Text(
        string="Description",
        compute="_compute_routing_description",
    )
    description_reference = fields.Reference(
        selection=[],
        string="Related Reference",
        compute="_compute_description_reference",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="eco_id.company_id.currency_id",
        readonly=True,
    )
    cost = fields.Monetary(
        string="Frozen Operation Cost",
        currency_field="currency_id",
    )
    cost_computed = fields.Monetary(
        string="Operation Cost",
        currency_field="currency_id",
        compute="_compute_cost_computed",
    )

    def _compute_description_reference(self):
        for line in self:
            line.description_reference = False

    @api.depends(
        "change_type",
        "workcenter_id",
        "old_operation_id",
        "old_operation_id.workcenter_id",
        "upd_time_mode",
        "upd_time_mode_batch",
    )
    def _compute_routing_description(self):
        for line in self:
            if line.change_type != "update":
                line.description = False
                continue
            notes = []
            old_wc = line.old_operation_id.workcenter_id
            if old_wc and line.workcenter_id and old_wc != line.workcenter_id:
                notes.append(
                    self.env._(
                        "Work center: %(old)s -> %(new)s",
                        old=old_wc.name,
                        new=line.workcenter_id.name,
                    )
                )
            if line.upd_time_mode:
                notes.append(
                    self.env._(
                        "Duration mode: %(mode)s",
                        mode=line.upd_time_mode,
                    )
                )
            if line.upd_time_mode_batch:
                sign = "+" if line.upd_time_mode_batch > 0 else ""
                notes.append(
                    self.env._(
                        "Batch count: %(sign)s%(delta)s",
                        sign=sign,
                        delta=line.upd_time_mode_batch,
                    )
                )
            line.description = "\n".join(notes) if notes else False

    @api.depends(
        "eco_id.state",
        "cost",
        "change_type",
        "operation_id",
        "operation_id.cost",
        "old_operation_id",
        "old_operation_id.cost",
    )
    def _compute_cost_computed(self):
        for line in self:
            if line.eco_id and line.eco_id.state == "done":
                line.cost_computed = line.cost
                continue
            if line.change_type == "add":
                delta = line.operation_id.cost if line.operation_id else 0.0
            elif line.change_type == "remove":
                delta = -(line.operation_id.cost if line.operation_id else 0.0)
            else:
                new_cost = line.operation_id.cost if line.operation_id else 0.0
                old_cost = line.old_operation_id.cost if line.old_operation_id else 0.0
                delta = new_cost - old_cost
            currency = line.currency_id
            line.cost_computed = currency.round(delta) if currency else delta
