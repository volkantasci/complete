# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class MrpRoutingWorkcenter(models.Model):
    _inherit = "mrp.routing.workcenter"

    quality_point_ids = fields.One2many(
        comodel_name="quality.point",
        inverse_name="operation_id",
        string="Instructions",
        copy=True,
    )
    quality_point_count = fields.Integer(
        string="Instructions Count",
        compute="_compute_quality_point_count",
    )
    employee_ratio = fields.Float(
        string="Employee Capacity",
        default=1.0,
        help="Number of operators concurrently expected to run this operation.",
    )
    default_picking_type_ids = fields.One2many(
        comodel_name="stock.picking.type",
        compute="_compute_default_picking_type_ids",
        string="Manufacturing Operation Types",
    )

    @api.depends("quality_point_ids", "quality_point_ids.active")
    def _compute_quality_point_count(self):
        for op in self:
            op.quality_point_count = len(op.quality_point_ids.filtered("active"))

    def _compute_default_picking_type_ids(self):
        mrp_types = self.env["stock.picking.type"].search([("code", "=", "mrp_operation")])
        for op in self:
            op_company = op.company_id
            company_types = mrp_types.filtered(
                lambda t, c=op_company: not c or t.company_id == c
            )
            op.default_picking_type_ids = company_types or mrp_types

    def write(self, vals):
        res = super().write(vals)
        if "active" in vals:
            points = self.with_context(active_test=False).mapped("quality_point_ids")
            if points:
                points.write({"active": bool(vals["active"])})
        return res


class MrpBom(models.Model):
    _inherit = "mrp.bom"

    operation_count = fields.Integer(
        string="Operations Count",
        compute="_compute_operation_and_step_counts",
    )
    quality_point_count = fields.Integer(
        string="Instructions",
        compute="_compute_operation_and_step_counts",
    )

    @api.depends("operation_ids", "operation_ids.quality_point_count")
    def _compute_operation_and_step_counts(self):
        for bom in self:
            bom.operation_count = len(bom.operation_ids)
            bom.quality_point_count = sum(bom.operation_ids.mapped("quality_point_count"))

    def action_open_bom_operations(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Operations"),
            "res_model": "mrp.routing.workcenter",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("bom_id", "=", self.id)],
            "context": {
                "default_bom_id": self.id,
                "bom_id_invisible": True,
            },
        }
