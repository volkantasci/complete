# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HrTimesheetMergeWizard(models.TransientModel):
    _name = "hr_timesheet.merge.wizard"
    _description = "Merge Timesheets Wizard"

    timesheet_ids = fields.Many2many(
        comodel_name="account.analytic.line",
        string="Timesheets",
        domain="[('project_id', '!=', False), ('validated', '=', False)]",
        required=True,
    )
    name = fields.Char(
        string="Description",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=False,
    )
    date = fields.Date(
        string="Date",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=False,
        required=True,
    )
    unit_amount = fields.Float(
        string="Time Spent",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=False,
    )
    encoding_uom_id = fields.Many2one(
        comodel_name="uom.uom",
        string="Encoding Unit",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=True,
    )
    project_id = fields.Many2one(
        comodel_name="project.project",
        string="Project",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=False,
        required=True,
        domain="[('allow_timesheets', '=', True)]",
    )
    task_id = fields.Many2one(
        comodel_name="project.task",
        string="Task",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=False,
        domain="[('project_id', '=?', project_id), ('allow_timesheets', '=', True)]",
    )
    employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Employee",
        compute="_compute_defaults_from_lines",
        precompute=True,
        store=True,
        readonly=False,
        required=True,
    )

    @api.depends("timesheet_ids")
    def _compute_defaults_from_lines(self):
        for wiz in self:
            lines = wiz.timesheet_ids
            if not lines:
                wiz.name = "/"
                wiz.date = fields.Date.context_today(wiz)
                wiz.unit_amount = 0.0
                wiz.encoding_uom_id = False
                wiz.project_id = False
                wiz.task_id = False
                wiz.employee_id = wiz.env.user.employee_id
                continue
            unique_names = sorted(
                {
                    (ln.name or "").strip()
                    for ln in lines
                    if (ln.name or "").strip() and (ln.name or "").strip() != "/"
                }
            )
            wiz.name = " / ".join(unique_names) if unique_names else "/"
            wiz.date = max(lines.mapped("date"))
            wiz.unit_amount = round(sum(lines.mapped("unit_amount")), 4)
            wiz.encoding_uom_id = lines[0].encoding_uom_id
            wiz.project_id = lines[0].project_id
            wiz.task_id = lines[0].task_id
            wiz.employee_id = lines[0].employee_id

    @api.constrains("timesheet_ids")
    def _check_timesheet_ids(self):
        for wiz in self:
            if len(wiz.timesheet_ids) < 2:
                raise ValidationError(self.env._("Select at least two draft timesheets to merge."))
            if any(ln.validated for ln in wiz.timesheet_ids):
                raise ValidationError(self.env._("Validated timesheets cannot be merged."))
            uoms = wiz.timesheet_ids.mapped("encoding_uom_id")
            if len(uoms) > 1:
                raise ValidationError(
                    self.env._(
                        "All selected timesheets must share a single encoding unit of measure."
                    )
                )

    def action_merge(self):
        self.ensure_one()
        self._check_timesheet_ids()
        merged = self.env["account.analytic.line"].create(
            {
                "name": self.name or "/",
                "date": self.date,
                "unit_amount": self.unit_amount,
                "project_id": self.project_id.id,
                "task_id": self.task_id.id if self.task_id else False,
                "employee_id": self.employee_id.id,
            }
        )
        self.timesheet_ids.unlink()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("Timesheets merged into one entry."),
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
            "merged_id": merged.id,
        }
