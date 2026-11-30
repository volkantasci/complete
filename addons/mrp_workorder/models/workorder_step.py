# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models


class CompleteOperationStepTemplate(models.Model):
    _name = "complete.operation.step.template"
    _description = "BOM Operation Instruction Step Template"
    _order = "sequence, id"

    operation_id = fields.Many2one(
        comodel_name="mrp.routing.workcenter",
        string="BOM Operation",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    title = fields.Char(string="Step Title", required=True)
    step_type = fields.Selection(
        selection=[
            ("instructions", "Instructions"),
            ("passfail", "Quality Pass / Fail"),
            ("measure", "Numeric Measurement"),
        ],
        string="Step Type",
        default="instructions",
        required=True,
    )
    note = fields.Text(string="Operator Instructions")
    norm_min = fields.Float(string="Tolerance Min", default=0.0)
    norm_max = fields.Float(string="Tolerance Max", default=0.0)


class CompleteWorkorderStep(models.Model):
    _name = "complete.workorder.step"
    _description = "Shop Floor Work Order Step"
    _order = "sequence, id"

    workorder_id = fields.Many2one(
        comodel_name="mrp.workorder",
        string="Work Order",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        related="workorder_id.company_id",
        store=True,
        readonly=True,
    )
    sequence = fields.Integer(default=10)
    title = fields.Char(string="Step Title", required=True)
    step_type = fields.Selection(
        selection=[
            ("instructions", "Instructions"),
            ("passfail", "Quality Pass / Fail"),
            ("measure", "Numeric Measurement"),
        ],
        string="Step Type",
        default="instructions",
        required=True,
    )
    note = fields.Text(string="Operator Instructions")
    norm_min = fields.Float(string="Tolerance Min", default=0.0)
    norm_max = fields.Float(string="Tolerance Max", default=0.0)
    measure_value = fields.Float(string="Measured Value", default=0.0)
    result = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("pass", "Passed"),
            ("fail", "Failed"),
        ],
        string="Status",
        default="pending",
        required=True,
    )
    completed_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Completed By",
        readonly=True,
    )
    completed_date = fields.Datetime(string="Completed On", readonly=True)

    def action_complete_step(self, result="pass", measure_value=False):
        """Record completion or quality check outcome for this shop floor step."""
        self.ensure_one()
        outcome = result
        vals = {
            "completed_by_id": self.env.user.id,
            "completed_date": fields.Datetime.now(),
        }
        if self.step_type == "measure" and measure_value is not False:
            val = float(measure_value)
            vals["measure_value"] = val
            if self.norm_max > self.norm_min:
                outcome = "pass" if (self.norm_min <= val <= self.norm_max) else "fail"
        vals["result"] = outcome if outcome in ("pass", "fail") else "pass"
        self.write(vals)
        return vals["result"]
