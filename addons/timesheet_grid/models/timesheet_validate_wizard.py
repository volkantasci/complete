# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models
from odoo.exceptions import AccessError, UserError


class CompleteTimesheetValidateWizard(models.TransientModel):
    _name = "complete.timesheet.validate.wizard"
    _description = "Batch Validate Timesheets"

    date_upto = fields.Date(
        string="Validate Up To Date",
        required=True,
        default=fields.Date.context_today,
        help="All unvalidated timesheets dated on or before this date will be locked.",
    )
    employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        string="Employees",
        help="Leave empty to validate all employees in the current company.",
    )
    project_ids = fields.Many2many(
        comodel_name="project.project",
        string="Projects",
        domain=[("allow_timesheets", "=", True)],
        help="Leave empty to include all timesheet-enabled projects.",
    )

    def action_validate_batch(self):
        self.ensure_one()
        allowed = self.env.su or self.env.user.has_group("hr_timesheet.group_hr_timesheet_approver")
        if not allowed:
            raise AccessError(
                self.env._("Only Timesheet Approvers or Administrators can run batch validation.")
            )
        domain = [
            ("company_id", "=", self.env.company.id),
            ("project_id", "!=", False),
            ("validated", "=", False),
            ("date", "<=", self.date_upto),
        ]
        if self.employee_ids:
            domain.append(("employee_id", "in", self.employee_ids.ids))
        if self.project_ids:
            domain.append(("project_id", "in", self.project_ids.ids))
        entries = self.env["account.analytic.line"].search(domain)
        if not entries:
            raise UserError(
                self.env._("No unvalidated timesheets match the selected criteria.")
            )
        entries.action_validate_timesheet()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Timesheets Validated"),
                "message": self.env._("%d timesheet entries have been validated.", len(entries)),
                "type": "success",
                "sticky": False,
            },
        }
