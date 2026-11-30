# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, api, fields, models


class MrpProductionAdditionalWorkorder(models.TransientModel):
    _name = "mrp_production.additional.workorder"
    _description = "Add Additional Work Order to Manufacturing Order"

    production_id = fields.Many2one(
        comodel_name="mrp.production",
        string="Manufacturing Order",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        related="production_id.company_id",
        readonly=True,
    )
    name = fields.Char(string="Title", required=True)
    blocked_by_workorder_id = fields.Many2one(
        comodel_name="mrp.workorder",
        string="Insert after operation",
        domain="[('production_id', '=', production_id), ('state', '!=', 'cancel')]",
    )
    workcenter_id = fields.Many2one(
        comodel_name="mrp.workcenter",
        string="Work Center",
        required=True,
        domain="[('company_id', 'in', [company_id, False])]",
    )
    duration_expected = fields.Float(
        string="Expected Duration",
        default=60.0,
    )
    date_start = fields.Datetime(
        string="Date Start",
        default=fields.Datetime.now,
    )
    employee_assigned_ids = fields.Many2many(
        comodel_name="hr.employee",
        string="Employee",
        domain="[('company_id', 'in', [company_id, False])]",
    )

    @api.onchange("blocked_by_workorder_id")
    def _onchange_blocked_by(self):
        if self.blocked_by_workorder_id and self.blocked_by_workorder_id.date_finished:
            self.date_start = self.blocked_by_workorder_id.date_finished

    def add_workorder(self):
        self.ensure_one()
        mo = self.production_id
        prev_wo = self.blocked_by_workorder_id
        existing_wos = mo.workorder_ids.filtered(lambda w: w.state != "cancel").sorted("sequence")
        if prev_wo:
            seq = (prev_wo.sequence or 0) + 1
            for after_wo in existing_wos.filtered(lambda w: w.sequence >= seq):
                after_wo.sequence += 1
        else:
            seq = (existing_wos[-1].sequence + 10) if existing_wos else 10

        start_dt = self.date_start or fields.Datetime.now()
        end_dt = start_dt + timedelta(minutes=max(1.0, float(self.duration_expected or 0.0)))

        vals = {
            "name": self.name,
            "production_id": mo.id,
            "workcenter_id": self.workcenter_id.id,
            "uom_id": mo.uom_id.id,
            "duration_expected": max(0.0, float(self.duration_expected or 0.0)),
            "sequence": seq,
            "date_start": start_dt,
            "date_finished": end_dt,
            "employee_assigned_ids": [Command.set(self.employee_assigned_ids.ids)],
        }
        if prev_wo:
            vals["blocked_by_workorder_ids"] = [Command.link(prev_wo.id)]

        new_wo = self.env["mrp.workorder"].create(vals)

        # Re-wire any downstream workorders that depended on prev_wo to depend on new_wo
        if prev_wo:
            dependents = mo.workorder_ids.filtered(
                lambda w: w.id != new_wo.id and prev_wo in w.blocked_by_workorder_ids
            )
            for dep in dependents:
                dep.write(
                    {
                        "blocked_by_workorder_ids": [
                            Command.unlink(prev_wo.id),
                            Command.link(new_wo.id),
                        ]
                    }
                )

        if mo.state in ("confirmed", "progress", "to_close"):
            new_wo._compute_state()
        return {"type": "ir.actions.act_window_close", "infos": {"workorder_id": new_wo.id}}
