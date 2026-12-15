# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import _, api, fields, models


class FieldServiceTimesheetLine(models.Model):
    _inherit = "account.analytic.line"

    planning_slot_id = fields.Many2one(  # timesheet shift link
        "planning.slot",
        string="Intervention",
        index="btree_not_null",
        ondelete="set null",
        check_company=True,
    )

    def action_view_field_service_intervention(self):  # open intervention
        self.ensure_one()
        slot = self.planning_slot_id
        if not slot:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": _("Intervention"),
            "res_model": "planning.slot",
            "res_id": slot.id,
            "view_mode": "form",
        }

    @api.depends("planning_slot_id.sale_line_id")
    def _compute_so_line(self):
        super()._compute_so_line()
        for line in self.filtered(lambda t: t.planning_slot_id and not t.so_line):
            so_line = line._timesheet_determine_sale_line()
            if so_line:
                line.so_line = so_line

    def _timesheet_determine_sale_line(self):
        line = self.ensure_one() if len(self) == 1 else self[:1]
        if line.planning_slot_id and line.planning_slot_id.sale_line_id:
            return line.planning_slot_id.sale_line_id
        if hasattr(super(), "_timesheet_determine_sale_line"):
            return super(FieldServiceTimesheetLine, line)._timesheet_determine_sale_line()
        return self.env["sale.order.line"]
