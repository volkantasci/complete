# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields, models, tools
from odoo.exceptions import AccessError


class EditBillableTimeTarget(models.Model):  # sql view model
    _name = "edit.billable.time.target"  # view model
    _description = "Edit Billable Time Target"
    _auto = False
    _order = "name asc"
    _rec_name = "name"

    employee_id = fields.Many2one(
        "hr.employee", string="Employee", readonly=True
    )
    name = fields.Char(string="Name", readonly=True)
    resource_calendar_id = fields.Many2one(
        "resource.calendar", string="Working Hours", readonly=True
    )
    company_id = fields.Many2one("res.company", string="Company", readonly=True)
    department_id = fields.Many2one("hr.department", string="Department", readonly=True)
    job_id = fields.Many2one("hr.job", string="Job Position", readonly=True)
    parent_id = fields.Many2one("hr.employee", string="Manager", readonly=True)
    timesheet_manager_id = fields.Many2one("res.users",
        string="Timesheet Approver", readonly=True
    )
    work_email = fields.Char(string="Work Email", readonly=True)
    work_phone = fields.Char(string="Work Phone", readonly=True)
    user_id = fields.Many2one("res.users", string="User", readonly=True)
    active = fields.Boolean(string="Active", readonly=True)
    billable_time_target = fields.Float(
        string="Monthly Billable Target", readonly=False
    )

    def init(self):
        self.env.cr.execute(
            "ALTER TABLE hr_employee ADD COLUMN IF NOT EXISTS billable_time_target double precision"
        )
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            f"""
            CREATE OR REPLACE VIEW {self._table} AS (  -- employee target columns
                SELECT
                    e.id AS id,
                    e.id AS employee_id,
                    e.name AS name,
                    e.company_id AS company_id,
                    e.parent_id AS parent_id,
                    e.active AS active,
                    e.user_id AS user_id,
                    e.work_email AS work_email,
                    e.work_phone AS work_phone,
                    v.department_id AS department_id,
                    v.job_id AS job_id,
                    v.resource_calendar_id AS resource_calendar_id,
                    e.timesheet_manager_id AS timesheet_manager_id,
                    e.billable_time_target AS billable_time_target
                FROM hr_employee e
                LEFT JOIN hr_version v ON v.id = e.current_version_id  -- version data
            )
            """
        )

    def _check_target_write_access(self, vals):
        if "billable_time_target" not in vals:
            return
        if self.env.su or self.env.user.has_group(
            "hr_timesheet.group_hr_timesheet_approver"
        ):
            return
        raise AccessError(
            self.env._(
                "Only timesheet approvers or managers may update monthly billable targets."
            )
        )

    def write(self, vals):
        self._check_target_write_access(vals)
        if "billable_time_target" in vals:
            for record in self:
                record.employee_id.sudo().write(
                    {"billable_time_target": vals["billable_time_target"]}
                )
        return True
