# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.addons.timer.utils.timer_utils import round_time_spent
from odoo.exceptions import AccessError, RedirectWarning, UserError
from odoo.fields import Domain


def _extract_domain_eq_values(domain):
    vals = {}
    for item in domain or []:
        if isinstance(item, list | tuple) and len(item) == 3 and item[1] in ("=", ">=", "<="):
            fname, op, val = item
            if op == "=":
                vals[fname] = val
            elif fname == "date" and op == ">=" and "date" not in vals:
                vals["date"] = val
    return vals


class AccountAnalyticLine(models.Model):
    _name = "account.analytic.line"
    _inherit = ["account.analytic.line", "timer.mixin"]
    _disable_data_merge = True

    amount = fields.Monetary(copy=False)
    validated = fields.Boolean(
        string="Validated line",
        default=False,
        store=True,
        copy=False,
        readonly=True,
        aggregator="bool_and",
        help="Indicates whether a manager or timesheet approver has locked this entry.",
    )
    validated_status = fields.Selection(
        selection=[("draft", "Draft"), ("validated", "Validated")],
        string="Validated Status",
        compute="_compute_validated_status",
        required=True,
    )
    user_can_validate = fields.Boolean(
        string="User Can Validate",
        compute="_compute_user_can_validate",
    )
    is_hatched = fields.Boolean(
        string="Is Hatched",
        compute="_compute_is_hatched",
    )

    @api.depends("validated")
    def _compute_validated_status(self):
        for line in self:
            line.validated_status = "validated" if line.validated else "draft"

    @api.depends("validated")
    def _compute_is_hatched(self):
        for line in self:
            line.is_hatched = not bool(line.validated)

    @api.depends("employee_id", "project_id", "project_id.user_id")
    @api.depends_context("uid")
    def _compute_user_can_validate(self):
        user = self.env.user
        is_mgr = self.env.su or user.has_group("hr_timesheet.group_timesheet_manager")
        if is_mgr:
            self.user_can_validate = True
            return
        if not user.has_group("hr_timesheet.group_hr_timesheet_approver"):
            self.user_can_validate = False
            return
        team_emp_ids = set(self._get_approver_team_employee_ids(user))
        for line in self:
            emp = line.employee_id
            if not emp:
                line.user_can_validate = True
            elif emp.user_id == user:
                line.user_can_validate = bool(
                    emp.timesheet_manager_id == user
                    or (emp.parent_id and emp.parent_id.user_id == user)
                )
            elif emp.id in team_emp_ids:
                line.user_can_validate = True
            elif line.project_id and line.project_id.user_id == user:
                line.user_can_validate = True
            else:
                line.user_can_validate = False

    def _is_readonly(self):
        self.ensure_one()
        return super()._is_readonly() or bool(self.validated)

    @api.constrains("unit_amount", "project_id")
    def _check_timesheet_unit_amount(self):
        for line in self:
            if line.project_id and abs(float(line.unit_amount or 0.0)) > 999999:
                raise UserError(
                    self.env._("Timesheet durations cannot exceed six digits (999,999).")
                )

    @api.model
    def _get_approver_team_employee_ids(self, user=None):
        """Return IDs of employees that `user` is permitted to approve (R5)."""
        user = user or self.env.user
        Employee = self.env["hr.employee"].sudo()
        direct = Employee.search(
            [
                "|",
                "|",
                ("timesheet_manager_id", "=", user.id),
                ("parent_id.user_id", "=", user.id),
                "&",
                ("parent_id", "=", False),
                ("timesheet_manager_id", "=", False),
            ]
        )
        # Include hierarchical subordinates of the user's own employee record
        user_emps = Employee.search([("user_id", "=", user.id)])
        subordinates = (
            Employee.search([("id", "child_of", user_emps.ids)]) - user_emps
            if user_emps
            else Employee
        )
        allowed = direct | subordinates
        # Exclude self unless explicitly set as own manager or timesheet approver
        for own_emp in user_emps:
            self_approved = bool(
                own_emp.timesheet_manager_id == user
                or (own_emp.parent_id and own_emp.parent_id.user_id == user)
            )
            if not self_approved:
                allowed -= own_emp
        return allowed.ids

    def _is_user_approver_for_employee(self, employee):
        user = self.env.user
        if self.env.su or user.has_group("hr_timesheet.group_timesheet_manager"):
            return True
        if not user.has_group("hr_timesheet.group_hr_timesheet_approver"):
            return False
        if not employee:
            return True
        return employee.id in set(self._get_approver_team_employee_ids(user))

    def _get_domain_for_validation_timesheets(self, validated=False):
        today = fields.Date.context_today(self)
        domain = Domain([("project_id", "!=", False), ("validated", "=", bool(validated))])
        if not validated:
            domain &= Domain([("date", "<=", today)])
        user = self.env.user
        if not (self.env.su or user.has_group("hr_timesheet.group_timesheet_manager")):
            team_ids = self._get_approver_team_employee_ids(user)
            domain &= Domain(
                [
                    "|",
                    ("employee_id", "in", team_ids),
                    "&",
                    ("project_id.user_id", "=", user.id),
                    ("employee_id.user_id", "!=", user.id),
                ]
            )
        return domain

    def check_if_allowed(self, vals=None, delete=False):
        """Enforce role restrictions, validated immutability, and last-validated-date lock."""
        if self.env.su or self.env.user.has_group("hr_timesheet.group_timesheet_manager"):
            return True
        today = fields.Date.context_today(self)
        vals = vals or {}

        if "validated" in vals and not self.env.context.get("bypass_validated_write"):
            raise AccessError(
                self.env._(
                    "Only Timesheet Approvers or Administrators may change validation state."
                )
            )

        for line in self:
            if not line.project_id and not vals.get("project_id"):
                continue
            emp = line.employee_id
            if not emp and vals.get("employee_id"):
                emp = self.env["hr.employee"].sudo().browse(vals["employee_id"])
            if not emp:
                emp = self.env.user.employee_id.sudo()
            is_team_approver = self._is_user_approver_for_employee(emp)

            if line.validated and not is_team_approver:
                raise AccessError(
                    self.env._(
                        "This timesheet has already been validated and cannot be altered. "
                        "Ask your manager or timesheet approver if a correction is required."
                    )
                )

            cutoff = emp.sudo().last_validated_timesheet_date if emp else False
            if not is_team_approver and cutoff:
                check_dates = []
                if line.date:
                    check_dates.append(fields.Date.to_date(line.date))
                if vals.get("date"):
                    check_dates.append(fields.Date.to_date(vals["date"]))
                for dt in check_dates:
                    if dt and dt <= cutoff and dt != today:
                        raise AccessError(
                            self.env._(
                                "Timesheets dated on or before %s are validated and locked. "
                                "Contact your manager or timesheet approver to reopen them.",
                                fields.Date.to_string(cutoff),
                            )
                        )
        return True

    def _check_can_create(self):
        super()._check_can_create()
        return self.check_if_allowed(vals=None, delete=False)

    def _check_can_write(self, vals):
        super()._check_can_write(vals)
        guarded = {
            "unit_amount",
            "date",
            "project_id",
            "task_id",
            "employee_id",
            "name",
            "validated",
        }
        if guarded.intersection(vals):
            self.check_if_allowed(vals=vals, delete=False)
        return True

    def _unlink_if_manager(self):
        return self.check_if_allowed(vals=None, delete=True)

    @api.model_create_multi
    def create(self, vals_list):
        # R4: Auto-create an employee when zero employees exist and a timesheet is created
        Employee = self.env["hr.employee"].sudo()
        needs_bootstrap = any(v.get("project_id") and not v.get("employee_id") for v in vals_list)
        if needs_bootstrap and Employee.search_count([]) == 0:
            new_emp = Employee.create(
                {
                    "name": self.env.user.name,
                    "user_id": self.env.user.id,
                    "company_id": self.env.company.id,
                }
            )
            for vals in vals_list:
                if vals.get("project_id") and not vals.get("employee_id"):
                    vals["employee_id"] = new_emp.id

        records = super().create(vals_list)
        records.filtered("project_id")._check_can_create()
        return records

    def unlink(self):
        self._unlink_if_manager()
        return super().unlink()

    def _recompute_employee_last_validated_date(self, employees):
        if not employees:
            return
        grouped = self.sudo()._read_group(
            [
                ("project_id", "!=", False),
                ("validated", "=", True),
                ("employee_id", "in", employees.ids),
            ],
            groupby=["employee_id"],
            aggregates=["date:max"],
        )
        max_by_emp = {emp.id: max_dt for emp, max_dt in grouped if emp}
        for emp in employees.sudo():
            emp.last_validated_timesheet_date = max_by_emp.get(emp.id, False)

    def action_validate_timesheet(self):
        """Approve eligible draft timesheets and update employees' last validated dates."""
        user = self.env.user
        allowed = self.env.su or user.has_group("hr_timesheet.group_hr_timesheet_approver")
        if not allowed:
            raise AccessError(
                self.env._(
                    "Only a designated manager or timesheet approver may approve team timesheets."
                )
            )
        use_notif = self.env.context.get("use_notification", True)
        dom = self._get_domain_for_validation_timesheets(validated=False)
        if self:
            dom = Domain.AND([dom, Domain([("id", "in", self.ids)])])
        targets = self.search(dom)
        if not targets:
            if not use_notif:
                return False
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "message": self.env._(
                        "No eligible timesheets to validate (entries may be future-dated "
                        "or outside your team)."
                    ),
                    "sticky": False,
                },
            }

        targets.with_context(bypass_validated_write=True).sudo().write({"validated": True})
        affected_emps = targets.mapped("employee_id")
        for emp in affected_emps.sudo():
            emp_dates = targets.filtered(lambda t, e=emp: t.employee_id == e).mapped("date")
            max_dt = max(emp_dates) if emp_dates else False
            if max_dt and (
                not emp.last_validated_timesheet_date or max_dt > emp.last_validated_timesheet_date
            ):
                emp.last_validated_timesheet_date = max_dt

        if not use_notif:
            return True
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("Timesheets have been validated."),
                "sticky": False,
            },
        }

    def action_invalidate_timesheet(self):
        """Re-open validated timesheets back to draft and recalculate employee lock dates."""
        user = self.env.user
        allowed = self.env.su or user.has_group("hr_timesheet.group_hr_timesheet_approver")
        if not allowed:
            raise AccessError(
                self.env._(
                    "Only a designated manager or timesheet approver may reset "
                    "validated timesheets."
                )
            )
        use_notif = self.env.context.get("use_notification", True)
        dom = self._get_domain_for_validation_timesheets(validated=True)
        if self:
            dom = Domain.AND([dom, Domain([("id", "in", self.ids)])])
        targets = self.search(dom)
        if not targets:
            if not use_notif:
                return False
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": self.env._("There are no validated timesheets eligible to reset."),
                    "sticky": False,
                },
            }

        affected_emps = targets.mapped("employee_id")
        targets.with_context(bypass_validated_write=True).sudo().write({"validated": False})
        self._recompute_employee_last_validated_date(affected_emps)

        if not use_notif:
            return True
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("Validated timesheets were reset to draft."),
                "sticky": False,
            },
        }

    @api.model
    def _get_rounding_values(self):
        icp = self.env["ir.config_parameter"].sudo()
        min_dur = icp.get_int("timesheet_grid.timesheet_min_duration")
        rounding = icp.get_int("timesheet_grid.timesheet_rounding")
        if not icp.get_str("timesheet_grid.timesheet_min_duration"):
            min_dur = 15
        if not icp.get_str("timesheet_grid.timesheet_rounding"):
            rounding = 15
        return {
            "minimum_duration": max(0, int(min_dur)),
            "rounding": max(0, int(rounding)),
        }

    @api.model
    def _get_timesheet_systray_pre_filled_form_fields(self):
        """Fields a new timesheet may receive from the systray prefill context (R11)."""
        return ["task_id"]

    @api.model
    def default_get(self, fields_list):
        """Drop stale or inaccessible systray-prefilled fields from new defaults (R11)."""
        res = super().default_get(fields_list)
        prefill = self.env.context.get("timesheet_systray_prefill")
        if not isinstance(prefill, dict) or not prefill:
            return res
        for fname in self._get_timesheet_systray_pre_filled_form_fields():
            if fname not in prefill or fname not in fields_list:
                continue
            value = prefill[fname]
            field = self._fields.get(fname)
            if not value or not field or not field.comodel_name:
                continue
            try:
                available = bool(self.env[field.comodel_name].search([("id", "=", value)]))
            except AccessError:
                available = False
            if available:
                res[fname] = value
            else:
                res.pop(fname, None)
        return res

    def action_round_timesheet_time(self):
        """Round each entry's unit_amount using configured timer minimum & rounding step."""
        self.ensure_one()
        cfg = self._get_rounding_values()
        minutes_spent = float(self.unit_amount or 0.0) * 60.0
        rounded_min = round_time_spent(minutes_spent, cfg["minimum_duration"], cfg["rounding"])
        rounded_hours = round(rounded_min / 60.0, 4)
        self.unit_amount = rounded_hours
        return rounded_hours

    def _get_timesheets_to_merge(self):
        """Return the lines eligible for the merge wizard.

        Default: draft lines with a project set. Extensions may narrow the
        selection further (for example lines already reinvoiced on a posted move).
        """
        return self.filtered(lambda ln: ln.project_id and not ln.validated)

    def action_merge_timesheets(self):
        """Open the Merge Timesheets wizard when at least two eligible entries are selected."""
        drafts = self._get_timesheets_to_merge()
        if len(drafts) < 2:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": self.env._(
                        "There are no timesheets to merge: select at least two draft "
                        "timesheets with a project."
                    ),
                    "sticky": False,
                },
            }
        uoms = drafts.mapped("encoding_uom_id")
        if len(uoms) > 1:
            raise UserError(
                self.env._("Timesheets with different encoding units cannot be merged together.")
            )
        unique_names = sorted(
            {
                (ln.name or "").strip()
                for ln in drafts
                if (ln.name or "").strip() and (ln.name or "").strip() != "/"
            }
        )
        wizard = self.env["hr_timesheet.merge.wizard"].create(
            {
                "timesheet_ids": [fields.Command.set(drafts.ids)],
                "name": " / ".join(unique_names) if unique_names else "/",
                "project_id": drafts[0].project_id.id,
                "task_id": drafts[0].task_id.id if drafts[0].task_id else False,
                "employee_id": drafts[0].employee_id.id,
                "date": max(drafts.mapped("date")),
                "unit_amount": round(sum(drafts.mapped("unit_amount")), 4),
                "encoding_uom_id": drafts[0].encoding_uom_id.id
                if drafts[0].encoding_uom_id
                else False,
            }
        )
        return {
            "name": self.env._("Merge Timesheets"),
            "type": "ir.actions.act_window",
            "res_model": "hr_timesheet.merge.wizard",
            "res_id": wizard.id,
            "views": [[False, "form"]],
            "target": "new",
        }

    @api.model
    def _get_recently_used_records(self, groupby_field, domain=None, limit=8):
        """Return IDs of most recently written projects/tasks timesheeted by current user."""
        if groupby_field not in self._fields:
            return []
        dom = Domain.AND(
            [
                Domain(
                    [
                        ("user_id", "=", self.env.user.id),
                        ("project_id", "!=", False),
                        (groupby_field, "!=", False),
                    ]
                ),
                Domain(domain or []),
            ]
        )
        rows = self.search_read(dom, [groupby_field], order="write_date desc, id desc", limit=80)
        seen = []
        for row in rows:
            val = row.get(groupby_field)
            rec_id = val[0] if isinstance(val, list | tuple) else val
            if rec_id and rec_id not in seen:
                seen.append(rec_id)
                if len(seen) >= limit:
                    break
        return seen

    @api.model
    def grid_update_cell(self, domain, measure_field_name, value):
        """Apply delta `value` to a timesheet grid cell per R1/R2/R3/A10."""
        delta = round(float(value or 0.0), 4)
        if abs(delta) < 1e-6:
            return False

        if abs(delta) > 999999:
            raise UserError(self.env._("Timesheet durations cannot exceed six digits (999,999)."))

        lines = self.search(domain or [])
        if lines:
            first = lines[0]
            if first.project_id and not first.project_id.allow_timesheets:
                raise UserError(
                    self.env._(
                        "Hours cannot be logged on project '%s' because timesheets are disabled.",
                        first.project_id.display_name,
                    )
                )
            if len(lines) == 1 and not first.validated:
                new_val = round(float(first[measure_field_name] or 0.0) + delta, 4)
                first.write({measure_field_name: new_val})
                return first.id
            # Multi-entry or validated cell: copy first entry with '/' and delta
            first.check_if_allowed(vals={measure_field_name: delta})
            copied = first.copy({"name": "/", measure_field_name: delta})
            return copied.id

        # Empty cell: resolve project, task, employee, and date from domain + context
        extracted = _extract_domain_eq_values(domain)
        ctx = self.env.context
        project_id = extracted.get("project_id") or ctx.get("default_project_id")
        task_id = extracted.get("task_id") or ctx.get("default_task_id")
        employee_id = extracted.get("employee_id") or ctx.get("default_employee_id")
        entry_date = (
            extracted.get("date") or ctx.get("default_date") or fields.Date.context_today(self)
        )

        if not project_id and task_id:
            task = self.env["project.task"].browse(int(task_id)).exists()
            if task and task.project_id:
                project_id = task.project_id.id

        if not project_id:
            form_view = self.env.ref(
                "hr_timesheet.hr_timesheet_line_form", raise_if_not_found=False
            )
            action = {
                "name": self.env._("New Timesheet"),
                "type": "ir.actions.act_window",
                "res_model": "account.analytic.line",
                "views": [[form_view.id if form_view else False, "form"]],
                "target": "new",
                "context": {
                    "default_unit_amount": delta,
                    "default_date": fields.Date.to_string(fields.Date.to_date(entry_date)),
                    **({"default_employee_id": employee_id} if employee_id else {}),
                    "is_timesheet": 1,
                },
            }
            raise RedirectWarning(
                self.env._(
                    "A project is required to log time directly in this cell. "
                    "Group the grid by Project or use the form dialog to pick a project."
                ),
                action,
                self.env._("Open Form"),
            )

        project = self.env["project.project"].browse(int(project_id)).exists()
        if project and not project.allow_timesheets:
            raise UserError(
                self.env._(
                    "Hours cannot be logged on project '%s' because timesheets are disabled.",
                    project.display_name,
                )
            )

        create_vals = {
            "name": "/",
            "project_id": int(project_id),
            "date": fields.Date.to_date(entry_date),
            measure_field_name: delta,
        }
        if task_id:
            create_vals["task_id"] = int(task_id)
        if employee_id:
            create_vals["employee_id"] = int(employee_id)
        elif self.env.user.employee_id:
            create_vals["employee_id"] = self.env.user.employee_id.id

        rec = self.create(create_vals)
        return rec.id

    @api.model
    def grid_unavailability(self, start_date, end_date, groupby="", res_ids=()):
        """Compute unavailable full dates per employee, current user, or company (R8)."""
        start_d = fields.Date.to_date(start_date)
        end_d = fields.Date.to_date(end_date)
        start_str = fields.Date.to_string(start_d)
        end_str = fields.Date.to_string(end_d)
        start_ts = f"{start_str} 00:00:00"
        end_ts = f"{end_str} 23:59:59"

        def _calendar_unusual(cal, tz_name=None):
            if not cal or cal._is_flexible():
                return []
            # A resource calendar carries no timezone of its own: use the employee's zone when
            # given, otherwise the current user's (R16.3 company-calendar fallback).
            tz = ZoneInfo(tz_name or self.env.user.tz or "UTC")
            s_dt = datetime.combine(start_d, time.min, tzinfo=tz)
            e_dt = datetime.combine(end_d, time.max, tzinfo=tz)
            unusual = cal._get_unusual_days(s_dt, e_dt, company_id=cal.company_id)
            return sorted(dt for dt, is_off in unusual.items() if is_off)

        def _employee_unusual(emp):
            if emp._is_flexible():
                return []
            unusual = emp._get_unusual_days(start_ts, end_ts)
            days = sorted(dt for dt, is_off in unusual.items() if is_off)
            if not days:
                cal = emp.resource_calendar_id or emp.company_id.resource_calendar_id
                return _calendar_unusual(cal, tz_name=emp.tz)
            return days

        if groupby == "employee_id" and res_ids:
            emps = self.env["hr.employee"].sudo().browse([int(r) for r in res_ids if r]).exists()
            return {emp.id: _employee_unusual(emp) for emp in emps}

        if self.env.context.get("get_current_user_unavailable_dates"):
            emp = self.env.user.employee_id.sudo()
            if emp:
                return {False: _employee_unusual(emp)}

        return {False: _calendar_unusual(self.env.company.resource_calendar_id)}

    @api.model
    def get_grid_carryover_rows(self, domain, row_fields, start_date, end_date):
        """Return previous-week carry-over rows and assigned favorite tasks (R7)."""
        today = fields.Date.context_today(self)
        start_d = fields.Date.to_date(start_date)
        end_d = fields.Date.to_date(end_date)
        if end_d < today or not row_fields:
            return []

        valid_fields = [f for f in row_fields if f in self._fields]
        if not valid_fields:
            return []

        carry_rows = []
        seen_keys = set()

        def _add_row(parts):
            key = "|".join(f"{p['field']}:{p['token']}" for p in parts)
            if key in seen_keys:
                return
            seen_keys.add(key)
            carry_rows.append({"section": None, "rows": parts})

        # (a) Previous period entries matching domain (7 days for Day/Week, 30 days for Month+)
        span_days = (end_d - start_d).days + 1
        lookback_days = 30 if span_days > 14 else 7
        prev_start = start_d - timedelta(days=lookback_days)
        prev_end = start_d - timedelta(days=1)
        prev_dom = Domain.AND(
            [
                Domain(domain or []),
                Domain([("date", ">=", prev_start), ("date", "<=", prev_end)]),
            ]
        )
        prev_groups = self._read_group(prev_dom, groupby=valid_fields, aggregates=["__count"])
        for grp in prev_groups:
            parts = []
            for fname, raw_v in zip(valid_fields, grp[: len(valid_fields)], strict=True):
                if isinstance(raw_v, models.BaseModel) and raw_v:
                    parts.append(
                        {
                            "field": fname,
                            "token": str(raw_v.id),
                            "value": raw_v.id,
                            "label": raw_v.display_name,
                            "res_id": raw_v.id,
                        }
                    )
                else:
                    parts.append(
                        {
                            "field": fname,
                            "token": "__none__",
                            "value": False,
                            "label": "",
                            "res_id": None,
                        }
                    )
            _add_row(parts)

        # (b) Assigned active tasks on timesheet-enabled projects (cap 5 default, 15 when filtered)
        if "project_id" in valid_fields and "task_id" in valid_fields:

            def _is_explicit_proj_task_clause(clause):
                if not (isinstance(clause, list | tuple) and len(clause) == 3):
                    return False
                fname, op, val = clause
                if fname == "project_id" and op in ("!=", "=") and val in (False, None):
                    return False
                return fname in ("project_id", "task_id")

            explicit_clauses = [c for c in (domain or []) if _is_explicit_proj_task_clause(c)]
            has_proj_task_filter = bool(explicit_clauses)
            limit = 15 if has_proj_task_filter else 5
            task_dom = [
                ("allow_timesheets", "=", True),
                ("state", "not in", ["1_done", "1_canceled"]),
                ("user_ids", "in", [self.env.user.id]),
            ]
            if has_proj_task_filter:
                for clause in explicit_clauses:
                    if clause[0] == "project_id":
                        task_dom.append(clause)
                    elif clause[0] == "task_id":
                        task_dom.append(["id", clause[1], clause[2]])
            else:
                # Default unfiltered expansion: only period-relevant or starred tasks (R7)
                task_dom.extend(
                    [
                        "|",
                        ("priority", "=", "1"),
                        "&",
                        ("date_deadline", ">=", start_d),
                        ("date_deadline", "<=", end_d),
                    ]
                )
            extra_tasks = self.env["project.task"].get_additional_groups(
                task_dom,
                {"id": {}, "display_name": {}, "project_id": {"fields": {"display_name": {}}}},
                limit=limit,
            )
            for td in extra_tasks:
                proj = td.get("project_id")
                if not proj:
                    continue
                parts = []
                for fname in valid_fields:
                    if fname == "project_id":
                        parts.append(
                            {
                                "field": "project_id",
                                "token": str(proj["id"]),
                                "value": proj["id"],
                                "label": proj["display_name"],
                                "res_id": proj["id"],
                            }
                        )
                    elif fname == "task_id":
                        parts.append(
                            {
                                "field": "task_id",
                                "token": str(td["id"]),
                                "value": td["id"],
                                "label": td["display_name"],
                                "res_id": td["id"],
                            }
                        )
                    else:
                        parts.append(
                            {
                                "field": fname,
                                "token": "__none__",
                                "value": False,
                                "label": "",
                                "res_id": None,
                            }
                        )
                _add_row(parts)

        return carry_rows

    def action_timer_start(self):
        self.check_if_allowed()
        return super().action_timer_start()

    def action_timer_stop(self):
        self.ensure_one()
        self.check_if_allowed()
        elapsed_minutes = super().action_timer_stop()
        if elapsed_minutes:
            cfg = self._get_rounding_values()
            billed_min = round_time_spent(elapsed_minutes, cfg["minimum_duration"], cfg["rounding"])
            self.unit_amount = round(float(self.unit_amount or 0.0) + billed_min / 60.0, 4)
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
        """Compatibility wrapper when complete_web_grid helper is invoked directly."""
        delta = round(float(new_value) - float(old_value), 4)
        cell_domain = [
            *(domain or []),
            *(row_domain or []),
            [col_field, ">=", col_start],
            [col_field, "<", col_end],
        ]
        rec_id = self.grid_update_cell(cell_domain, measure_field, delta)
        return {"delta": delta, "record_id": rec_id}
