# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models
from odoo.tools.safe_eval import safe_eval


class ProjectTimesheetForecastPlanningSlot(models.Model):
    _inherit = "planning.slot"

    allow_timesheets = fields.Boolean(
        string="Timesheets Allowed",
        compute="_compute_allow_timesheets",
        search="_search_allow_timesheets",
        compute_sudo=True,
        help="Whether the linked project accepts timesheet entries.",
    )
    timesheet_ids = fields.Many2many(
        comodel_name="account.analytic.line",
        string="Timesheets",
        compute="_compute_timesheet_ids",
        help="Timesheet lines counted against this shift (R16).",
    )
    effective_hours = fields.Float(
        string="Effective Time",
        compute="_compute_effective_hours",
        store=True,
        compute_sudo=True,
        help="Sum of the recorded timesheet amounts matching this shift.",
    )
    percentage_hours = fields.Float(
        string="Progress %",
        compute="_compute_percentage_hours",
        store=True,
        compute_sudo=True,
        help="Share of the allocated hours already recorded as timesheets.",
    )

    # ------------------------------------------------------------------
    # Timesheet-enabled flag & matching domain (R16)
    # ------------------------------------------------------------------
    @api.depends("project_id.allow_timesheets")
    def _compute_allow_timesheets(self):
        for slot in self:
            slot.allow_timesheets = bool(slot.project_id.allow_timesheets)

    @api.model
    def _search_allow_timesheets(self, operator, value):
        return [("project_id.allow_timesheets", operator, value)]

    def _get_timesheet_domain(self) -> list:
        """Timesheet lines counted against this shift.

        Matches the shift project, its assigned public employees and its date
        window; when a task is linked, the task and all its sub-tasks are
        included, otherwise only task-less project lines count. Public
        employees keep the domain buildable without HR read rights.
        """
        self.ensure_one()
        domain = [
            ("project_id", "=", self.project_id.id),
            ("employee_id", "in", self.employee_public_ids.ids),
        ]
        start_dt, end_dt = self.start_datetime, self.end_datetime
        if start_dt and end_dt:
            domain += [
                ("date", ">=", fields.Date.to_date(self.start_datetime)),
                ("date", "<=", fields.Date.to_date(self.end_datetime)),
            ]
        if self.task_id:
            domain += [
                "|",
                ("task_id", "=", self.task_id.id),
                ("task_id", "child_of", self.task_id.id),
            ]
        else:
            domain += [("task_id", "=", False)]
        return domain

    @api.depends("project_id", "task_id", "employee_public_ids", "start_datetime", "end_datetime")
    def _compute_timesheet_ids(self) -> None:
        for slot in self:
            if not slot.project_id or not slot.employee_public_ids:
                slot.timesheet_ids = self.env["account.analytic.line"]
                continue
            slot.timesheet_ids = self.env["account.analytic.line"].search(
                slot._get_timesheet_domain()
            )

    @api.depends("project_id", "task_id", "resource_ids", "start_datetime", "end_datetime")
    def _compute_effective_hours(self):
        for slot in self:
            slot.effective_hours = sum(slot.timesheet_ids.mapped("unit_amount"))

    @api.depends("effective_hours", "allocated_hours")
    def _compute_percentage_hours(self) -> None:
        for slot in self:
            slot.percentage_hours = (
                slot.effective_hours / slot.allocated_hours * 100
                if slot.allocated_hours
                else 0.0
            )

    # ------------------------------------------------------------------
    # CRUD-driven recomputation trigger (W4 step 1)
    # ------------------------------------------------------------------
    def _recompute_progress_from_timesheets(self):
        """Refresh cached progress values after timesheet lines moved."""
        self.invalidate_recordset(["timesheet_ids", "effective_hours", "percentage_hours"])
        self._compute_timesheet_ids()
        self._compute_effective_hours()
        self._compute_percentage_hours()

    # ------------------------------------------------------------------
    # Gantt capacity bar for the project grouping
    # ------------------------------------------------------------------
    def _gantt_progress_bar_group_by_field(self, group_field):
        """Groupings whose bar compares shift hours against the project allocation."""
        return group_field == "project_id"

    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        """Add the project allocation bar on top of the shipped resource bars."""
        if group_field == "project_id":
            return self._gantt_progress_bar_project_id(record_ids, period_start, period_stop)
        return super()._gantt_progress_bar(group_field, record_ids, period_start, period_stop)

    def _gantt_progress_bar_project_id(self, record_ids, period_start, period_stop):
        """Bars comparing dated shift hours inside the window vs project allocations."""
        if not record_ids or not period_start or not period_stop:
            return {}
        projects = self.env["project.project"].sudo().browse(record_ids).exists()
        bars = {}
        for project in projects:
            slots = self.search(
                [
                    ("project_id", "=", project.id),
                    ("start_datetime", "<=", period_stop),
                    ("end_datetime", ">=", period_start),
                    ("start_datetime", "!=", False),
                    ("end_datetime", "!=", False),
                    ("company_id", "in", self.env.companies.ids),
                ]
            )
            planned = sum(slots.mapped("allocated_hours"))
            bars[project.id] = {
                "value": round(planned, 2),
                "max_value": round(project.allocated_hours, 2),
            }
        return bars

    # ------------------------------------------------------------------
    # Recorded stat button
    # ------------------------------------------------------------------
    def action_open_timesheets(self):
        """Open the timesheets matching this shift through the all-timesheets action."""
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_timesheet.timesheet_action_all")
        action["domain"] = self._get_timesheet_domain()
        raw_ctx = action.get("context") or {}
        if isinstance(raw_ctx, str):
            raw_ctx = safe_eval(raw_ctx)
        context = dict(raw_ctx)
        if self.project_id:
            context["default_project_id"] = self.project_id.id
        if self.task_id:
            context["default_task_id"] = self.task_id.id
        employees = self.employee_public_ids
        if employees:
            context["default_employee_id"] = employees[:1].id
        if self.start_datetime:
            context["default_date"] = fields.Date.to_string(self.start_datetime)
        action["context"] = context
        return action

    # ------------------------------------------------------------------
    # My Timesheets grid carry-over source (A25)
    # ------------------------------------------------------------------
    @api.model
    def get_timesheet_grid_carryover_shifts(self, start_date, end_date, row_fields, limit=50):
        """Published shifts of the current user overlapping the grid window.

        Returned as ``{project_id, task_id}`` display-value pairs so the
        timesheet grid can merge them into its carry-over rows without any
        client-side knowledge of shift internals.
        """
        domain = [
            ("state", "=", "2_published"),
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
            ("project_id.allow_timesheets", "=", True),
            ("resource_ids.user_id", "=", self.env.uid),
        ]
        start = fields.Date.to_string(fields.Date.to_date(start_date))
        end = fields.Date.to_string(fields.Date.to_date(end_date))
        if start and end:
            domain += [
                ("start_datetime", "<=", f"{end} 23:59:59"),
                ("end_datetime", ">=", f"{start} 00:00:00"),
            ]
        slots = self.search(domain, limit=limit)
        wanted = [name for name in (row_fields or []) if name in ("project_id", "task_id")]
        result = []
        for slot in slots:
            row = {}
            for field_name in wanted:
                record = getattr(slot, field_name)
                row[field_name] = [record.id, record.display_name] if record else False
            result.append(row)
        return result