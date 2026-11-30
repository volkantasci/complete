# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import math

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class ResCompany(models.Model):
    _inherit = "res.company"

    timesheet_timer_min_minutes = fields.Integer(
        string="Minimum Timer Duration (min)",
        default=0,
        help="Minimum billable duration in minutes applied when a live timesheet timer stops.",
    )
    timesheet_timer_rounding_minutes = fields.Integer(
        string="Timer Rounding Step (min)",
        default=0,
        help="Round stopped timer durations upward to multiples of this many minutes (0 = exact).",
    )


class AccountAnalyticLine(models.Model):
    _name = "account.analytic.line"
    _inherit = ["account.analytic.line", "timer.mixin"]

    validated = fields.Boolean(
        string="Validated",
        default=False,
        readonly=True,
        copy=False,
        help="Locked after manager approval so employees cannot alter approved hours.",
    )
    validated_by_id = fields.Many2one(
        comodel_name="res.users",
        string="Validated By",
        readonly=True,
        copy=False,
    )
    validated_date = fields.Datetime(
        string="Validated On",
        readonly=True,
        copy=False,
    )

    @api.model
    def _apply_timer_rounding(self, raw_minutes, company=None):
        """Apply company minimum duration and upward rounding step to timer minutes."""
        minutes = max(0.0, float(raw_minutes or 0.0))
        if minutes <= 0.0:
            return 0.0
        comp = company or self.env.company
        min_dur = max(0, int(comp.timesheet_timer_min_minutes or 0))
        step = max(0, int(comp.timesheet_timer_rounding_minutes or 0))
        if min_dur and minutes < min_dur:
            minutes = float(min_dur)
        if step > 0:
            minutes = float(math.ceil(minutes / step) * step)
        return minutes

    def _assert_not_locked_by_validation(self):
        """Prevent non-administrators from editing or deleting manager-validated lines."""
        is_admin = self.env.su or self.env.user.has_group("hr_timesheet.group_timesheet_manager")
        if is_admin:
            return
        if self.filtered(lambda entry: entry.project_id and entry.validated):
            raise UserError(
                self.env._(
                    "Validated timesheets are locked and can only be modified by a "
                    "Timesheet Administrator."
                )
            )

    def write(self, vals):
        guarded = {"unit_amount", "date", "project_id", "task_id", "employee_id", "name"}
        if guarded.intersection(vals):
            self._assert_not_locked_by_validation()
        return super().write(vals)

    def unlink(self):
        self._assert_not_locked_by_validation()
        return super().unlink()

    def _set_validation_stamp(self, approved):
        stamp = {
            "validated": bool(approved),
            "validated_by_id": self.env.user.id if approved else False,
            "validated_date": fields.Datetime.now() if approved else False,
        }
        self.sudo().write(stamp)

    def action_validate_timesheet(self):
        """Approve selected timesheet entries and lock them from employee edits."""
        allowed = self.env.su or self.env.user.has_group("hr_timesheet.group_hr_timesheet_approver")
        if not allowed:
            raise AccessError(
                self.env._("Only Timesheet Approvers or Administrators can validate timesheets.")
            )
        targets = self.filtered(lambda entry: entry.project_id and not entry.validated)
        if not targets:
            return False
        targets._set_validation_stamp(True)
        return True

    def action_invalidate_timesheet(self):
        """Re-open validated timesheet entries (Administrator only)."""
        allowed = self.env.su or self.env.user.has_group("hr_timesheet.group_timesheet_manager")
        if not allowed:
            raise AccessError(
                self.env._("Only Timesheet Administrators can re-open validated timesheets.")
            )
        targets = self.filtered("validated")
        if not targets:
            return False
        targets._set_validation_stamp(False)
        return True

    def action_timer_start(self):
        self._assert_not_locked_by_validation()
        return super().action_timer_start()

    def action_timer_stop(self):
        """Stop the running timer and log rounded elapsed duration onto unit_amount."""
        self.ensure_one()
        self._assert_not_locked_by_validation()
        elapsed_minutes = super().action_timer_stop()
        if elapsed_minutes:
            billed_minutes = self._apply_timer_rounding(elapsed_minutes, company=self.company_id)
            added_hours = round(billed_minutes / 60.0, 4)
            self.unit_amount = round(float(self.unit_amount or 0.0) + added_hours, 4)
        return elapsed_minutes

    @api.model
    def complete_grid_adjust(
        self,
        domain,
        row_domain,
        col_field,
        col_start,
        col_end,
        measure_field,
        new_value,
        old_value,
    ):
        """Default newly created grid timesheet rows to the signed-in employee."""
        ctx = dict(self.env.context)
        if "default_employee_id" not in ctx and self.env.user.employee_id:
            ctx["default_employee_id"] = self.env.user.employee_id.id
        return super(AccountAnalyticLine, self.with_context(**ctx)).complete_grid_adjust(
            domain=domain,
            row_domain=row_domain,
            col_field=col_field,
            col_start=col_start,
            col_end=col_end,
            measure_field=measure_field,
            new_value=new_value,
            old_value=old_value,
        )
