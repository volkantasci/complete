# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import random
import uuid
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.intervals import Intervals

_UTC = ZoneInfo("UTC")


def _as_utc(dt_val: datetime) -> datetime:
    if dt_val.tzinfo is None:
        return dt_val.replace(tzinfo=_UTC)
    return dt_val.astimezone(_UTC)


def _intervals_hours(ivs) -> float:
    return sum((stop - start).total_seconds() for start, stop, _meta in ivs) / 3600.0


def _fmt_hours_short(hours: float) -> str:
    mins = int(round(max(0.0, hours or 0.0) * 60))
    h, m = divmod(mins, 60)
    if m == 0:
        return f"{h}h"
    # Non-breaking space between hours and minutes (R5).
    return f"{h}h\u00a0{m:02d}m"


class CompletePlanningShift(models.Model):
    _name = "planning.slot"
    _description = "Planning Shift"
    _order = "start_datetime desc, id desc"
    _rec_name = "name"
    _check_company_auto = True

    _check_start_date_lower_end_date = models.Constraint(
        "CHECK(end_datetime > start_datetime)",
        "Shift end date must be strictly after start date.",
    )
    _check_allocated_hours_positive = models.Constraint(
        "CHECK(allocated_hours >= 0)",
        "Allocated hours cannot be negative.",
    )

    name = fields.Text(string="Note")
    resource_ids = fields.Many2many(
        string="Resources",
        comodel_name="resource.resource",
        relation="planning_slot_resource_resource_rel",
        column1="planning_slot_id",
        column2="resource_resource_id",
        group_expand="_group_expand_resource_ids",
        inverse="_inverse_resource_ids",
        falsy_value_label="Open Shifts",
    )
    resource_roles = fields.Many2many(
        string="Resource Roles",
        related="resource_ids.role_ids",
        readonly=True,
    )
    employee_ids = fields.Many2many(
        string="Employees",
        comodel_name="hr.employee",
        compute="_eval_shift_employees",
        compute_sudo=True,
        search="_lookup_shift_employees",
    )
    employee_public_ids = fields.Many2many(
        comodel_name="hr.employee.public",
        string="Public Employees",
        compute="_eval_shift_public_employees",
        compute_sudo=True,
        search="_lookup_shift_public_employees",
    )
    department_id = fields.Many2one(
        "hr.department",
        string="Department",
        compute="_eval_shift_department",
        compute_sudo=True,
        store=True,
        falsy_value_label="Open Shifts",
        ondelete="set null",
    )
    user_ids = fields.Many2many(
        "res.users",
        string="Users",
        compute="_eval_shift_users",
        compute_sudo=True,
        search="_lookup_shift_users",
    )
    manager_id = fields.Many2one(
        "hr.employee",
        string="Manager",
        compute="_eval_shift_manager",
        compute_sudo=True,
        store=True,
        falsy_value_label="Open Shifts",
        ondelete="set null",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        index=True,
        compute="_eval_shift_company",
        store=True,
        readonly=False,
        default=lambda rec: rec.env.company,
    )
    role_id = fields.Many2one(
        "planning.role",
        string="Role",
        help="Define the role required for this shift.",
        compute="_eval_shift_role",
        store=True,
        readonly=False,
        copy=True,
        index="btree_not_null",
        group_expand="_read_group_role_id",
        ondelete="set null",
    )
    color = fields.Integer(related="role_id.color", string="Color", readonly=True)
    was_copied = fields.Boolean(string="Copied From Previous Week", default=False, readonly=True)
    access_token = fields.Char(
        string="Access Token",
        default=lambda _rec: str(uuid.uuid4()),
        required=True,
        readonly=True,
        copy=False,
    )
    start_datetime = fields.Datetime(string="Start Date",
        compute="_eval_dates_from_template",
        store=True,
        readonly=False,
        copy=True,
    )
    end_datetime = fields.Datetime(string="End Date",
        compute="_eval_dates_from_template",
        store=True,
        readonly=False,
        copy=True,
    )
    allow_self_unassign = fields.Boolean(
        compute="_eval_unassign_policy", string="Allow Self Unassign"
    )
    self_unassign_days_before = fields.Integer(
        readonly=True,
        string="Self Unassign Days Before",
        related="company_id.planning_self_unassign_days_before",
    )
    unassign_deadline = fields.Datetime(
        string="Unassign Deadline",
        compute="_eval_unassign_cutoff",
    )
    is_unassign_deadline_passed = fields.Boolean(
        string="Is Unassign Deadline Passed",
        compute="_eval_unassign_cutoff",
    )
    conflicting_slot_ids = fields.Many2many(
        "planning.slot",
        string="Conflicting Shifts",
        compute="_eval_shift_conflicts",
    )
    overlap_slot_count = fields.Integer(
        string="Overlapping Shifts",
        compute="_eval_shift_conflicts",
        search="_lookup_shift_conflicts",
    )
    is_past = fields.Boolean(string="Is Past", compute="_eval_shift_past_flag")
    is_users_role = fields.Boolean(
        string="Is User's Role",
        compute="_eval_matches_user_role",
        search="_lookup_matches_user_role",
    )
    switch_employee_ids = fields.Many2many(
        comodel_name="hr.employee",
        relation="planning_slot_switch_hr_employee_rel",
        column1="planning_slot_id",
        column2="hr_employee_id",
        string="Switch Employees",
        copy=False,
    )
    request_to_switch = fields.Boolean(
        string="Replacement Requested",
        compute="_eval_replacement_state",
        compute_sudo=True,
    )
    is_user_switching = fields.Boolean(
        string="Current User Requesting Switch",
        compute="_eval_replacement_state",
        compute_sudo=True,
    )
    request_to_switch_msg = fields.Char(
        string="Switch Message",
        compute="_eval_replacement_state",
        compute_sudo=True,
    )
    resources_without_correct_role = fields.Char(
        string="Resources Without Role",
        compute="_eval_role_mismatch",
    )
    resources_without_correct_role_count = fields.Integer(
        string="Resources Without Role Count",
        compute="_eval_role_mismatch",
    )
    allocation_type = fields.Selection(
        [("planning", "Planning"), ("forecast", "Forecast")],
        string="Allocation Type",
        compute="_eval_alloc_kind",
    )
    allocated_hours = fields.Float(
        string="Allocated Time",
        compute="_eval_alloc_hours",
        store=True,
        readonly=False,
    )
    allocated_percentage = fields.Float(
        string="Allocated Time %",
        default=100.0,
        compute="_eval_alloc_pct",
        store=True,
        readonly=False,
        aggregator="avg",
    )
    duration = fields.Float(string="Duration", compute="_eval_working_duration")
    publication_warning = fields.Boolean(string="Modified Since Publication",
        default=False,
        compute="_eval_pub_dirty_flag",
        store=True,
        readonly=True,
        copy=False,
    )
    state = fields.Selection(
        [("1_draft", "Draft"), ("2_published", "Scheduled")],
        string="Status",
        default="1_draft",
        required=True,
        copy=False,
    )
    template_creation = fields.Boolean(
        string="Save as Template",
        compute="_eval_tpl_save_flag",
        inverse="_inverse_template_creation",
    )
    template_autocomplete_ids = fields.Many2many(
        "planning.slot.template",
        string="Available Templates",
        compute="_eval_candidate_templates",
    )
    template_id = fields.Many2one(
        "planning.slot.template",
        string="Shift Template",
        compute="_eval_matched_template",
        store=True,
        readonly=False,
        index="btree_not_null",
        ondelete="set null",
    )
    template_reset = fields.Boolean(string="Template Reset", default=False)
    previous_template_id = fields.Many2one(
        "planning.slot.template",
        string="Previous Template",
        ondelete="set null",
    )
    allow_template_creation = fields.Boolean(
        string="Allow Template Creation",
        compute="_eval_can_create_tpl",
    )
    recurrency_id = fields.Many2one(
        "planning.recurrency",
        string="Recurrence",
        readonly=True,
        index=True,
        ondelete="set null",
        copy=False,
    )
    repeat = fields.Boolean(
        string="Repeat",
        compute="_eval_recurrence_proxy",
        inverse="_inverse_repeat",
    )
    repeat_interval = fields.Integer(
        string="Repeat Every",
        default=1,
        compute="_eval_recurrence_proxy",
        inverse="_inverse_repeat",
    )
    repeat_unit = fields.Selection(
        [("day", "Days"), ("week", "Weeks"), ("month", "Months"), ("year", "Years")],
        string="Repeat Unit",
        default="week",
        compute="_eval_recurrence_proxy",
        inverse="_inverse_repeat",
    )
    repeat_type = fields.Selection(
        [
            ("forever", "Forever"),
            ("until", "Until"),
            ("x_times", "Number of Occurrences"),
        ],
        string="Repeat Type",
        default="forever",
        compute="_eval_recurrence_proxy",
        inverse="_inverse_repeat",
    )
    repeat_until = fields.Date(
        string="Repeat Until",
        compute="_eval_recurrence_proxy",
        inverse="_inverse_repeat",
    )
    repeat_number = fields.Integer(
        string="Repetitions",
        default=1,
        compute="_eval_recurrence_proxy",
        inverse="_inverse_repeat",
    )
    recurrence_update = fields.Selection(
        [
            ("this", "This shift"),
            ("subsequent", "This and following shifts"),
            ("all", "All shifts"),
        ],
        string="Recurrence Scope",
        default="this",
        store=False,
    )
    confirm_delete = fields.Boolean(
        string="Will Delete Future Shifts",
        compute="_eval_truncate_warning",
    )
    can_edit = fields.Boolean(string="Can Edit", compute="_eval_manager_editable")
    is_assigned_to_user = fields.Boolean(
        string="Assigned To Current User",
        compute="_eval_assigned_to_me",
    )
    is_hatched = fields.Boolean(string="Is Hatched", compute="_eval_hatched_visual")
    slot_properties = fields.Properties(
        string="Properties",
        definition="role_id.slot_properties_definition",
        precompute=False,
        copy=True,
    )

    # ------------------------------------------------------------------
    # Group Expand Helpers
    # ------------------------------------------------------------------
    @api.model
    def _group_expand_resource_ids(self, resources, domain) -> models.Model:
        if self.env.context.get("planning_expand_resource"):
            dom = [("company_id", "in", self.env.companies.ids + [False]), ("active", "=", True)]
            extra = self.env["resource.resource"].search(dom)
            return (resources | extra).sorted(key=lambda r: (r.name or "").lower())
        return resources

    @api.model
    def _read_group_role_id(self, roles, domain) -> models.Model:
        if self.env.context.get("planning_expand_role"):
            all_roles = self.env["planning.role"].search([])
            return (roles | all_roles).sorted(key=lambda r: (r.sequence, (r.name or "").lower()))
        return roles

    # ------------------------------------------------------------------
    # Display Name & Core Computed Fields
    # ------------------------------------------------------------------
    @api.depends("role_id.name", "name", "resource_ids.name")
    def _compute_display_name(self):
        for slot in self:
            parts = []
            if slot.role_id:
                parts.append(slot.role_id.name)
            elif not slot.resource_ids:
                parts.append(_("Open Shift"))
            else:
                parts.append(", ".join(slot.resource_ids.mapped("name")))
            if slot.name:
                parts.append("💬")
            slot.display_name = " ".join(parts)

    @api.depends("resource_ids", "resource_ids.employee_id")
    def _eval_shift_employees(self):
        for slot in self:
            # Managers without HR rights read resources elevated for the
            # employee link; the public/employee split is handled elsewhere.
            resources = slot.sudo().resource_ids.filtered(
                lambda r: r.resource_type == "user"
            )
            slot.employee_ids = resources.mapped("employee_id")

    def _lookup_shift_employees(self, operator, value):
        emps = self.env["hr.employee"].sudo().search([("id", operator, value)])
        return [("resource_ids", "in", emps.mapped("resource_id").ids)]

    @api.depends("resource_ids", "resource_ids.employee_id")
    def _eval_shift_public_employees(self):
        PubEmp = self.env["hr.employee.public"].sudo()
        for slot in self:
            emp_ids = slot.resource_ids.filtered(lambda r: r.resource_type == "user").mapped(
                "employee_id"
            ).ids
            slot.employee_public_ids = PubEmp.browse(emp_ids).exists()

    def _lookup_shift_public_employees(self, operator, value):
        emps = self.env["hr.employee.public"].sudo().search([("id", operator, value)])
        return [("resource_ids", "in", emps.mapped("resource_id").ids)]

    @api.depends("resource_ids", "resource_ids.employee_id.department_id")
    def _eval_shift_department(self):
        for slot in self:
            depts = slot.resource_ids.filtered(lambda r: r.resource_type == "user").mapped(
                "employee_id.department_id"
            )
            if depts:
                counts = Counter(depts.ids)
                slot.department_id = counts.most_common(1)[0][0]
            else:
                slot.department_id = False

    @api.depends("resource_ids", "resource_ids.user_id")
    def _eval_shift_users(self):
        for slot in self:
            slot.user_ids = slot.resource_ids.mapped("user_id")

    def _lookup_shift_users(self, operator, value):
        resources = self.env["resource.resource"].sudo().search([("user_id", operator, value)])
        return [("resource_ids", "in", resources.ids)]

    @api.depends("resource_ids", "resource_ids.employee_id.parent_id")
    def _eval_shift_manager(self):
        for slot in self:
            mgrs = slot.resource_ids.filtered(lambda r: r.resource_type == "user").mapped(
                "employee_id.parent_id"
            )
            if mgrs:
                counts = Counter(mgrs.ids)
                slot.manager_id = counts.most_common(1)[0][0]
            else:
                slot.manager_id = False

    @api.depends("resource_ids.company_id")
    def _eval_shift_company(self):
        for shift in self:
            comps = shift.resource_ids.mapped("company_id")
            if len(comps) == 1:
                shift.company_id = comps
            elif not shift.company_id:
                shift.company_id = self.env.company

    @api.depends("resource_ids", "template_id")
    def _eval_shift_role(self):
        for shift in self:
            tpl = shift.template_id
            if tpl and tpl.role_id:
                shift.role_id = tpl.role_id
            elif not shift.role_id and shift.resource_ids:
                def_roles = shift.resource_ids.sudo().mapped("default_role_id")
                if def_roles:
                    tally = Counter(def_roles.ids)
                    shift.role_id = tally.most_common(1)[0][0]

    def _inverse_resource_ids(self) -> None:
        add_mats = self.env.context.get("add_materials_assigned_to_employees", True)
        for slot in self:
            if add_mats and slot.resource_ids:
                paired_ids = slot.resource_ids.get_materials_assigned_to_human_resources()
                missing_mats = [mid for mid in paired_ids if mid not in slot.resource_ids.ids]
                if missing_mats:
                    slot.with_context(add_materials_assigned_to_employees=False).resource_ids = [
                        (4, mid) for mid in missing_mats
                    ]
            # Auto-publish material-only shifts (no human employees)
            if slot.resource_ids and not slot.resource_ids.filtered(
                lambda r: r.resource_type == "user"
            ):
                if slot.state == "1_draft":
                    slot.state = "2_published"
            # Prune switch_employee_ids for employees no longer assigned
            if slot.switch_employee_ids:
                assigned_emps = set(slot.employee_ids.ids)
                stale = slot.switch_employee_ids.filtered(
                    lambda e, kept=assigned_emps: e.id not in kept
                )
                if stale:
                    slot.switch_employee_ids = [(3, e.id) for e in stale]

    @api.depends("template_id")
    def _eval_dates_from_template(self):
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        for slot in self:
            tpl = slot.template_id
            if not tpl:
                continue
            base_utc = _as_utc(slot.start_datetime or datetime.utcnow())
            local_day = base_utc.astimezone(tz).date()
            s_mins = int(round(tpl.start_time * 60))
            e_mins = int(round(tpl.end_time * 60))
            sh, sm = divmod(s_mins, 60)
            eh, em = divmod(e_mins, 60)
            start_local = datetime(
                local_day.year, local_day.month, local_day.day, sh, sm, tzinfo=tz
            )
            day_offset = max(0, (tpl.duration_days or 1) - 1)
            if day_offset == 0 and e_mins <= s_mins:
                day_offset = 1
            end_day = local_day + timedelta(days=day_offset)
            end_local = datetime(end_day.year, end_day.month, end_day.day, eh, em, tzinfo=tz)
            slot.start_datetime = start_local.astimezone(_UTC).replace(tzinfo=None)
            slot.end_datetime = end_local.astimezone(_UTC).replace(tzinfo=None)

    @api.depends("start_datetime", "end_datetime", "role_id")
    def _eval_matched_template(self):
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        for slot in self:
            if not slot.template_id or not slot.start_datetime or not slot.end_datetime:
                continue
            tpl = slot.template_id
            ls = _as_utc(slot.start_datetime).astimezone(tz)
            le = _as_utc(slot.end_datetime).astimezone(tz)
            s_float = ls.hour + ls.minute / 60.0
            e_float = le.hour + le.minute / 60.0
            if (
                abs(s_float - tpl.start_time) > 0.02
                or abs(e_float - tpl.end_time) > 0.02
                or (tpl.role_id and slot.role_id != tpl.role_id)
            ):
                slot.template_id = False

    @api.depends("company_id", "resource_ids", "role_id", "template_id")
    def _eval_candidate_templates(self):
        Template = self.env["planning.slot.template"]
        for slot in self:
            comp_dom = ["|", ("company_id", "=", False), ("company_id", "=", slot.company_id.id)]
            roles = slot.resource_ids.sudo().mapped("role_ids")
            if slot.role_id:
                roles |= slot.role_id
            if roles:
                role_dom = ["|", ("role_id", "=", False), ("role_id", "in", roles.ids)]
                matches = Template.search(
                    comp_dom + role_dom, order="sequence asc, start_time asc", limit=10
                )
            else:
                matches = Template.search(
                    comp_dom, order="sequence asc, start_time asc", limit=10
                )
            if slot.template_id and slot.template_id not in matches:
                matches |= slot.template_id
            slot.template_autocomplete_ids = matches

    def _eval_tpl_save_flag(self):
        for slot in self:
            slot.template_creation = False

    def _inverse_template_creation(self) -> None:
        for slot in self:
            if slot.template_creation:
                slot.action_save_template()

    @api.depends("start_datetime", "end_datetime", "role_id")
    def _eval_can_create_tpl(self):
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        Template = self.env["planning.slot.template"]
        for slot in self:
            if not slot.start_datetime or not slot.end_datetime:
                slot.allow_template_creation = False
                continue
            ls = _as_utc(slot.start_datetime).astimezone(tz)
            le = _as_utc(slot.end_datetime).astimezone(tz)
            s_val = round(ls.hour + ls.minute / 60.0, 2)
            e_val = round(le.hour + le.minute / 60.0, 2)
            days = max(1, (le.date() - ls.date()).days + 1)
            dup = Template.search_count(
                [
                    ("start_time", "=", s_val),
                    ("end_time", "=", e_val),
                    ("duration_days", "=", days),
                    ("role_id", "=", slot.role_id.id or False),
                ],
                limit=1,
            )
            slot.allow_template_creation = not bool(dup)

    # ------------------------------------------------------------------
    # Working Hours, Allocation Type & Cyclic Hours <-> Percentage Sync (R1, R2)
    # ------------------------------------------------------------------
    def _get_working_hours_for_resources(self, resources, start_utc, end_utc, raw_hours=None):
        """Return the effective working hours of ``resources`` between two UTC datetimes.

        For each resource, duration-based days overlapped by the period contribute their
        day allowance capped at the period's duration and reduced by the leave hours that
        fall in the period; flexible resources keep their daily/weekly envelope; fixed
        days count their calendar work intervals.
        """
        resources = resources.sudo()
        if not resources:
            return 0.0
        if raw_hours is None:
            raw_hours = max(0.0, (end_utc - start_utc).total_seconds() / 3600.0)
        work_ivs, _cal_ivs = resources._get_planning_valid_work_intervals(start_utc, end_utc)
        hours_per_day = resources._get_planning_hours_per_day(start_utc, end_utc)
        dur_days = resources._planning_duration_based_days(start_utc, end_utc)
        day_windows = resources._expand_planning_duration_based_days(start_utc, end_utc)
        flexible = resources.filtered(lambda r: r._is_flexible())
        flex_ivs, flex_day, flex_week = ({}, {}, {})
        if flexible:
            flex_ivs, flex_day, flex_week = flexible._get_flexible_resource_valid_work_intervals(
                start_utc, end_utc
            )
        total = 0.0
        for res in resources:
            if res in flexible:
                total += res._get_flexible_resource_work_hours(
                    flex_ivs.get(res.id, Intervals()),
                    flex_day.get(res.id, {}),
                    flex_week.get(res.id, {}),
                )
                continue
            res_dur_days = dur_days.get(res.id) or {}
            res_windows = day_windows.get(res.id, Intervals())
            res_hours = 0.0
            if res_dur_days:
                tz = ZoneInfo(res.tz or self.env.user.tz or "UTC")
                for begin, _stop, _meta in res_windows:
                    day = begin.astimezone(tz).date()
                    allowance = hours_per_day.get(res.id, {}).get(day, 0.0)
                    if allowance <= 0:
                        continue
                    # Counted hours: the shift/period hours the resource could work on the
                    # duration-based day, capped by the day's allowance and reduced by the
                    # leave-covered hours (already applied in the day map).
                    res_hours += min(allowance, raw_hours)
                # Fixed days of a mixed calendar keep their interval hours.
                fixed_work = work_ivs.get(res.id, Intervals())
                for begin, stop, _meta in fixed_work - res_windows:
                    res_hours += (stop - begin).total_seconds() / 3600.0
                total += res_hours
            else:
                hrs = _intervals_hours(work_ivs.get(res.id, Intervals()))
                if hrs <= 0.0 and raw_hours is not None and raw_hours < 24.0:
                    hrs = raw_hours
                total += hrs
        return round(total, 4)

    def _get_working_hours_over_period(self, resources, start_val, end_val):
        """Return the working hours of ``resources`` over a period (UTC naive values)."""
        if not (start_val and end_val):
            return 0.0
        start_utc = _as_utc(start_val)
        end_utc = _as_utc(end_val)
        raw_hours = max(0.0, (end_utc - start_utc).total_seconds() / 3600.0)
        return self._get_working_hours_for_resources(resources, start_utc, end_utc, raw_hours)

    def _get_working_hours_for_slot(self) -> float:
        """Return effective working hours for a single slot across its assigned resources."""
        self.ensure_one()
        start_val, end_val = self.start_datetime, self.end_datetime
        if not (start_val and end_val):
            return 0.0
        start_utc = _as_utc(start_val)
        end_utc = _as_utc(end_val)
        raw_hours = max(0.0, (end_utc - start_utc).total_seconds() / 3600.0)
        if not self.resource_ids:
            if raw_hours < 24.0:
                return raw_hours
            comp_cal = self.company_id.resource_calendar_id
            if comp_cal:
                ivs = comp_cal._work_intervals_batch(start_utc, end_utc)[False]
                hrs = _intervals_hours(ivs)
                return hrs if hrs > 0 else raw_hours
            return raw_hours

        # For assigned shifts: prefer human resources when mixed, else all resources
        human_res = self.resource_ids.filtered(lambda r: r.resource_type == "user")
        target_res = human_res or self.resource_ids
        return self._get_working_hours_for_resources(target_res, start_utc, end_utc, raw_hours)

    @api.depends("start_datetime", "end_datetime")
    def _eval_alloc_kind(self):
        for shift in self:
            if shift.start_datetime and shift.end_datetime:
                hours_span = (shift.end_datetime - shift.start_datetime).total_seconds() / 3600.0
                shift.allocation_type = "planning" if hours_span < 24.0 else "forecast"
            else:
                shift.allocation_type = "planning"

    @api.depends("start_datetime", "end_datetime", "resource_ids")
    def _eval_working_duration(self):
        for slot in self:
            slot.duration = slot._get_working_hours_for_slot()

    @api.depends("start_datetime", "end_datetime", "resource_ids", "allocated_percentage")
    def _eval_alloc_hours(self):
        if self.env.context.get("planning_keep_allocated_hours"):
            return
        for shift in self:
            if not (shift.start_datetime and shift.end_datetime):
                continue
            work_h = shift._get_working_hours_for_slot()
            pct = shift.allocated_percentage if shift.allocated_percentage is not None else 100.0
            shift.allocated_hours = round(work_h * (pct / 100.0), 4)

    @api.depends("allocated_hours")
    def _eval_alloc_pct(self):
        for shift in self:
            if not (shift.start_datetime and shift.end_datetime):
                if not shift.allocated_percentage:
                    shift.allocated_percentage = 100.0
                continue
            work_h = shift._get_working_hours_for_slot()
            shift.allocated_percentage = (
                round(100.0 * (shift.allocated_hours / work_h), 2) if work_h > 0 else 100.0
            )

    # ------------------------------------------------------------------
    # Policy, Deadlines, Past, User Role, Switch & Mismatch Helpers
    # ------------------------------------------------------------------
    @api.depends("company_id.planning_employee_unavailabilities")
    def _eval_unassign_policy(self):
        for slot in self:
            slot.allow_self_unassign = (
                slot.company_id.planning_employee_unavailabilities == "unassign"
            )

    @api.depends("start_datetime", "company_id.planning_self_unassign_days_before")
    def _eval_unassign_cutoff(self):
        now = datetime.utcnow()
        for slot in self:
            if slot.start_datetime:
                days = max(0, slot.company_id.planning_self_unassign_days_before or 0)
                deadline = slot.start_datetime - timedelta(days=days)
                slot.unassign_deadline = deadline
                slot.is_unassign_deadline_passed = deadline < now
            else:
                slot.unassign_deadline = False
                slot.is_unassign_deadline_passed = False

    @api.depends("end_datetime")
    def _eval_shift_past_flag(self):
        now = datetime.utcnow()
        for slot in self:
            slot.is_past = bool(slot.end_datetime and slot.end_datetime < now)

    @api.depends("role_id")
    def _eval_matches_user_role(self):
        user_roles = self.env.user.employee_ids.sudo().mapped("planning_role_ids")
        for slot in self:
            if not slot.role_id or not user_roles:
                slot.is_users_role = True
            else:
                slot.is_users_role = slot.role_id in user_roles

    def _lookup_matches_user_role(self, operator, value):
        user_roles = self.env.user.employee_ids.sudo().mapped("planning_role_ids")
        want_true = (operator in ("=", "in") and bool(value)) or (
            operator in ("!=", "not in") and not bool(value)
        )
        if not user_roles:
            return [(1, "=", 1)] if want_true else [(0, "=", 1)]
        if want_true:
            return ["|", ("role_id", "=", False), ("role_id", "in", user_roles.ids)]
        return [("role_id", "!=", False), ("role_id", "not in", user_roles.ids)]

    @api.depends("switch_employee_ids", "switch_employee_ids.name")
    def _eval_replacement_state(self):
        my_emp_ids = set(self.env.user.employee_ids.ids)
        for slot in self:
            sw = slot.switch_employee_ids
            slot.request_to_switch = bool(sw)
            slot.is_user_switching = bool(set(sw.ids) & my_emp_ids)
            if sw:
                names = ", ".join(sw.mapped("name"))
                slot.request_to_switch_msg = _("%s is looking for a replacement", names)
            else:
                slot.request_to_switch_msg = ""

    @api.depends("resource_ids", "resource_ids.role_ids", "role_id")
    def _eval_role_mismatch(self):
        is_mgr = self.env.user.has_group("planning.group_planning_manager")
        for slot in self:
            if not is_mgr or not slot.role_id or not slot.resource_ids:
                slot.resources_without_correct_role = ""
                slot.resources_without_correct_role_count = 0
                continue
            target_role = slot.role_id
            bad = slot.resource_ids.sudo().filtered(
                lambda r, role=target_role: (
                    r.resource_type == "user"
                    and r.role_ids
                    and role not in r.role_ids
                )
            )
            slot.resources_without_correct_role = ", ".join(bad.mapped("name"))
            slot.resources_without_correct_role_count = len(bad)

    @api.depends("state", "resource_ids", "start_datetime", "end_datetime", "role_id")
    def _eval_pub_dirty_flag(self):
        # Flagged explicitly inside write(); compute keeps initial False on new records
        for slot in self:
            if slot.state != "2_published":
                slot.publication_warning = False

    def _eval_manager_editable(self):
        is_mgr = self.env.user.has_group("planning.group_planning_manager")
        for slot in self:
            slot.can_edit = is_mgr

    @api.depends("user_ids")
    def _eval_assigned_to_me(self):
        uid = self.env.uid
        for slot in self:
            slot.is_assigned_to_user = uid in slot.user_ids.ids

    @api.depends("state")
    def _eval_hatched_visual(self):
        for slot in self:
            slot.is_hatched = slot.state == "1_draft"

    # ------------------------------------------------------------------
    # Conflict / Overlap Detection (R3)
    # ------------------------------------------------------------------
    @api.depends("resource_ids", "start_datetime", "end_datetime", "allocated_percentage", "state")
    def _eval_shift_conflicts(self):
        is_mgr = self.env.user.has_group("planning.group_planning_manager")
        Slot = self.env["planning.slot"]
        for slot in self:
            if not slot.resource_ids or not slot.start_datetime or not slot.end_datetime:
                slot.conflicting_slot_ids = Slot
                slot.overlap_slot_count = 0
                continue
            dom = [
                ("resource_ids", "in", slot.resource_ids.ids),
                ("start_datetime", "<", slot.end_datetime),
                ("end_datetime", ">", slot.start_datetime),
                ("company_id", "in", self.env.companies.ids),
            ]
            origin_id = slot._origin.id if slot._origin else slot.id
            if isinstance(origin_id, int):
                dom.append(("id", "!=", origin_id))
            if not is_mgr:
                dom.append(("state", "=", "2_published"))
            candidates = Slot.search(dom)
            my_pct = slot.allocated_percentage or 0.0
            conflicts = candidates.filtered(
                lambda other, base=my_pct: (base + (other.allocated_percentage or 0.0)) > 100.0
            )
            slot.conflicting_slot_ids = conflicts if is_mgr else Slot
            slot.overlap_slot_count = len(conflicts)

    def _lookup_shift_conflicts(self, operator, value):
        is_mgr = self.env.user.has_group("planning.group_planning_manager")
        dom = [
            ("resource_ids", "!=", False),
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
            ("company_id", "in", self.env.companies.ids),
        ]
        if not is_mgr:
            dom.append(("state", "=", "2_published"))
        all_slots = self.search(dom)
        overlapping_ids = all_slots.filtered(lambda s: s.overlap_slot_count > 0).ids
        is_gt = operator in (">", ">=") and value >= 0 and not (operator == ">=" and value == 0)
        want_overlap = is_gt or (operator == "=" and value > 0) or (operator == "!=" and value == 0)
        if want_overlap:
            return [("id", "in", overlapping_ids)]
        return [("id", "not in", overlapping_ids)]

    def action_see_overlaping_slots(self) -> dict:
        self.ensure_one()
        ids = (self | self.conflicting_slot_ids).ids
        action = self.env["ir.actions.actions"]._for_xml_id(
            "planning.planning_action_schedule_by_resource"
        )
        action["name"] = _("Shifts in Conflict")
        action["domain"] = [("id", "in", ids)]
        action["context"] = {"search_default_group_by_resource": 1}
        return action

    # ------------------------------------------------------------------
    # Recurrence Proxy Fields & Constraints
    # ------------------------------------------------------------------
    @api.depends(
        "recurrency_id",
        "recurrency_id.repeat_interval",
        "recurrency_id.repeat_unit",
        "recurrency_id.repeat_type",
        "recurrency_id.repeat_until",
        "recurrency_id.repeat_number",
    )
    def _eval_recurrence_proxy(self):
        for slot in self:
            rec = slot.recurrency_id
            if rec:
                slot.repeat = True
                slot.repeat_interval = rec.repeat_interval
                slot.repeat_unit = rec.repeat_unit
                slot.repeat_type = rec.repeat_type
                slot.repeat_until = rec.repeat_until.date() if rec.repeat_until else False
                slot.repeat_number = rec.repeat_number
            else:
                slot.repeat = False
                slot.repeat_interval = slot.repeat_interval or 1
                slot.repeat_unit = slot.repeat_unit or "week"
                slot.repeat_type = slot.repeat_type or "forever"
                slot.repeat_until = False
                slot.repeat_number = slot.repeat_number or 1

    def _inverse_repeat(self) -> None:
        if self.env.context.get("planning_skip_recurrency"):
            return
        Recurrency = self.env["planning.recurrency"]
        for slot in self:
            if not slot.repeat:
                if slot.recurrency_id:
                    old_rec = slot.recurrency_id
                    slot.with_context(planning_skip_recurrency=True).write({"recurrency_id": False})
                    if not old_rec.slot_ids:
                        old_rec.unlink()
                continue
            if not (slot.start_datetime and slot.end_datetime):
                continue
            until_dt = (
                datetime.combine(slot.repeat_until, time(23, 59, 59))
                if slot.repeat_type == "until" and slot.repeat_until
                else False
            )
            rec_vals = {
                "repeat_interval": max(1, slot.repeat_interval or 1),
                "repeat_unit": slot.repeat_unit or "week",
                "repeat_type": slot.repeat_type or "forever",
                "repeat_until": until_dt,
                "repeat_number": slot.repeat_number if slot.repeat_type == "x_times" else 1,
            }
            if slot.recurrency_id:
                slot.recurrency_id.write(rec_vals)
                if until_dt:
                    slot.recurrency_id._delete_slot(until_dt)
                slot.recurrency_id._repeat_slot()
            else:
                rec_vals["company_id"] = slot.company_id.id
                rec = Recurrency.create(rec_vals)
                slot.with_context(planning_skip_recurrency=True).write({"recurrency_id": rec.id})
                rec._repeat_slot()

    @api.depends("recurrency_id", "repeat_type", "repeat_until")
    def _eval_truncate_warning(self):
        for slot in self:
            if slot.recurrency_id and slot.repeat_type == "until" and slot.repeat_until:
                cutoff = datetime.combine(slot.repeat_until, time(23, 59, 59))
                slot.confirm_delete = bool(
                    slot.recurrency_id.slot_ids.filtered(
                        lambda s, lim=cutoff: s.start_datetime and s.start_datetime > lim
                    )
                )
            else:
                slot.confirm_delete = False

    @api.constrains("repeat", "repeat_type", "repeat_until", "start_datetime")
    def _check_repeat_until(self) -> None:
        for slot in self:
            if (
                slot.repeat
                and slot.repeat_type == "until"
                and slot.repeat_until
                and slot.start_datetime
                and slot.repeat_until < slot.start_datetime.date()
            ):
                raise ValidationError(
                    _("The recurrence end date cannot be earlier than the shift start date.")
                )

    # ------------------------------------------------------------------
    # CRUD Overrides (Material Auto-Publish, Warning Flag, Recurrence Scope)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("access_token"):
                vals["access_token"] = str(uuid.uuid4())
        slots = super().create(vals_list)
        # Ensure material pairing & material-only auto-publish run cleanly
        slots._inverse_resource_ids()
        return slots

    def write(self, vals):
        if (
            not self.env.context.get("planning_skip_recurrency")
            and vals.get("recurrence_update") in ("subsequent", "all")
        ):
            scope = vals.pop("recurrence_update")
            return self.action_address_recurrency(scope, vals)

        # R8: guard against a non-manager planning user removing themselves from their shift.
        if (
            "resource_ids" in vals
            and not self.env.context.get("planning_skip_self_unassign_check")
            and not self.env.user.has_group("planning.group_planning_manager")
        ):
            new_res_ids = None
            cmds = vals.get("resource_ids") or []
            if isinstance(cmds, (list, tuple)) and all(
                isinstance(c, int) for c in cmds
            ):
                new_res_ids = set(cmds)
            else:
                for cmd in cmds:
                    if not isinstance(cmd, (list, tuple)) or not cmd:
                        continue
                    if cmd[0] == 6:
                        new_res_ids = set(cmd[2] or [])
                    elif cmd[0] == 5:
                        new_res_ids = set()
                    elif cmd[0] == 4 and new_res_ids is not None:
                        new_res_ids.add(cmd[1])
                    elif cmd[0] == 3 and new_res_ids is not None:
                        new_res_ids.discard(cmd[1])
            if new_res_ids is not None:
                for slot in self:
                    if not slot.is_assigned_to_user:
                        continue
                    my_emp = slot._get_current_user_employee(slot.company_id)
                    my_res = my_emp.resource_id
                    if my_res and my_res.id not in new_res_ids:
                        error = slot._get_self_unassign_error()
                        if error:
                            raise UserError(error)

        watched = {"resource_ids", "start_datetime", "end_datetime", "role_id"}
        check_warning = (
            bool(watched & set(vals))
            and "publication_warning" not in vals
            and "state" not in vals
        )
        old_emp_map = {}
        if check_warning:
            for slot in self:
                if slot.state == "2_published" and slot.employee_ids:
                    old_emp_map[slot.id] = slot.employee_ids

        # Clear switch requests if dates change (R9: elevated access so users without HR
        # rights can still clear them).
        dates_changed = "start_datetime" in vals or "end_datetime" in vals
        if dates_changed and "switch_employee_ids" not in vals and self:
            res = super(CompletePlanningShift, self.sudo()).write(
                dict(vals, switch_employee_ids=[(5, 0, 0)])
            )
        else:
            res = super().write(vals)

        # R9: unlink switch requests of employees no longer in the shift.
        if "resource_ids" in vals:
            for slot in self.sudo():
                if slot.switch_employee_ids:
                    assigned_emps = set(slot.employee_ids.ids)
                    stale = slot.switch_employee_ids.filtered(
                        lambda e, kept=assigned_emps: e.id not in kept
                    )
                    if stale:
                        slot.with_context(planning_skip_self_unassign_check=True).write(
                            {"switch_employee_ids": [(3, e.id) for e in stale]}
                        )

        if check_warning:
            to_warn = self.filtered(
                lambda s: s.state == "2_published" and s.employee_ids and s.id in old_emp_map
            )
            if to_warn:
                super(CompletePlanningShift, to_warn.sudo()).write(
                    {"publication_warning": True}
                )
            # Notify replaced human employees on published shifts
            for slot in self:
                prev_emps = old_emp_map.get(slot.id)
                if prev_emps and slot.employee_ids:
                    removed = prev_emps - slot.employee_ids
                    added = slot.employee_ids - prev_emps
                    if removed and added:
                        slot._notify_shift_reassigned(removed, added)
        return res

    def action_address_recurrency(self, scope, vals):
        """Apply ``vals`` across ``this``, ``subsequent``, or ``all`` recurring shifts."""
        vals = dict(vals or {})
        vals.pop("recurrence_update", None)
        for slot in self:
            if not slot.recurrency_id or scope == "this":
                targets = slot
            elif scope == "all":
                targets = slot.recurrency_id.slot_ids
            else:
                anchor_dt = slot.start_datetime
                targets = slot.recurrency_id.slot_ids.filtered(
                    lambda s, anc=anchor_dt: (
                        not anc or not s.start_datetime or s.start_datetime >= anc
                    )
                )
            # When shifting dates across occurrences, apply a relative delta per slot
            if len(targets) > 1 and ("start_datetime" in vals or "end_datetime" in vals):
                raw_ns = vals.get("start_datetime")
                raw_ne = vals.get("end_datetime")
                new_start = fields.Datetime.to_datetime(raw_ns) if raw_ns else slot.start_datetime
                new_end = fields.Datetime.to_datetime(raw_ne) if raw_ne else slot.end_datetime
                d_start = (
                    (new_start - slot.start_datetime)
                    if (new_start and slot.start_datetime)
                    else timedelta()
                )
                d_end = (
                    (new_end - slot.end_datetime)
                    if (new_end and slot.end_datetime)
                    else timedelta()
                )
                base_vals = {
                    k: v
                    for k, v in vals.items()
                    if k not in ("start_datetime", "end_datetime")
                }
                for tgt in targets:
                    tvals = dict(base_vals)
                    if tgt.start_datetime and d_start:
                        tvals["start_datetime"] = tgt.start_datetime + d_start
                    if tgt.end_datetime and d_end:
                        tvals["end_datetime"] = tgt.end_datetime + d_end
                    tgt.with_context(planning_skip_recurrency=True).write(tvals)
            else:
                targets.with_context(planning_skip_recurrency=True).write(vals)
        return True

    def action_unlink(self, scope="this"):
        """Recurrence-aware deletion called from Gantt/Calendar/Form/List/Kanban UI."""
        targets = self.env["planning.slot"]
        for slot in self:
            if not slot.recurrency_id or scope == "this":
                targets |= slot
            elif scope == "all":
                targets |= slot.recurrency_id.slot_ids
            else:
                anchor = slot.start_datetime
                targets |= slot.recurrency_id.slot_ids.filtered(
                    lambda s, anc=anchor: (
                        not anc or not s.start_datetime or s.start_datetime >= anc
                    )
                )
        recurrencies = targets.mapped("recurrency_id")
        targets.with_context(planning_skip_recurrency=True).unlink()
        for rec in recurrencies.exists():
            if not rec.slot_ids:
                rec.unlink()
        return True

    # ------------------------------------------------------------------
    # Publication, Unschedule, Template Save & Email Notifications
    # ------------------------------------------------------------------
    def _get_employee_contact_field(self):
        """Field holding the contact email used for planning notifications."""
        return "work_email"

    def _notify_shift_reassigned(self, old_employees, new_employees):
        self.ensure_one()
        tpl = self.env.ref(
            "planning.email_template_shift_switch_email", raise_if_not_found=False
        )
        if not tpl:
            return
        # R9: replacement email through public employees so it works for planning
        # managers without HR rights and with plain resource ids.
        new_names = ", ".join(new_employees.sudo().mapped("name"))
        contact_field = self._get_employee_contact_field()
        for emp in old_employees.sudo():
            email = getattr(emp, contact_field) or ""
            if not email:
                continue
            tpl.sudo().with_context(
                planning_old_employee=emp,
                planning_new_employee_names=new_names,
            ).send_mail(
                self.id,
                email_values={"email_to": email},
                force_send=False,
            )

    def get_employees_with_missing_data(self) -> list[dict]:
        """Return employees on ``self`` lacking work_email (used before single-shift Publish)."""
        emps = self.mapped("employee_ids").filtered(lambda e: not e.work_email)
        return [{"id": e.id, "name": e.name} for e in emps]

    def _get_employees_to_send_slot(self):
        """Eligible employees with a contact email for this shift (R10).

        Reads employees with elevated access: the shift's own public employees when it
        has assigned employees, otherwise (open shift) the active company employees with a
        contact email and no role or the shift's role.
        """
        self.ensure_one()
        contact_field = self._get_employee_contact_field()
        Employee = self.env["hr.employee"].sudo()
        if self.employee_public_ids:
            return self.employee_public_ids.sudo().filtered(
                lambda e: getattr(e, contact_field)
            )
        if self.resource_ids:
            return Employee.browse()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("active", "=", True),
            (contact_field, "!=", False),
        ]
        employees = Employee.search(domain)
        if self.role_id:
            employees = employees.filtered(
                lambda e: not e.planning_role_ids or self.role_id in e.planning_role_ids
            )
        return employees

    def _send_slot(self, employees):
        """Send the single-shift email to ``employees`` and publish a draft shift."""
        self.ensure_one()
        contact_field = self._get_employee_contact_field()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        tpl = self.env.ref("planning.email_template_slot_single", raise_if_not_found=False)
        with_email = employees.sudo().filtered(lambda e: getattr(e, contact_field))
        for emp in with_email:
            email = emp.sudo().employee_id[:1]
            if email:
                email._ensure_employee_token()
                token = email.employee_token
            else:
                token = False
            assign_path = f"/planning/assign/{token}/{self.id}" if token else False
            unassign_path = f"/planning/unassign/{token}/{self.id}" if token else False
            ctx = {
                "planning_employee": emp,
                "planning_assign_url": f"{base_url}{assign_path}" if assign_path else False,
                "planning_unassign_url": f"{base_url}{unassign_path}" if unassign_path else False,
                "planning_ics_url": f"{base_url}/slot/{self.access_token}.ics",
            }
            if tpl:
                tpl.sudo().with_context(**ctx).send_mail(
                    self.id,
                    email_values={"email_to": getattr(emp, contact_field)},
                    force_send=False,
                )
        if self.state == "1_draft":
            self.write({"state": "2_published", "publication_warning": False})
        return True

    def _get_slot_not_sent_message(self):
        """Warning notification when published public employees have no contact email."""
        self.ensure_one()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "warning",
                "message": _(
                    "The shift was published but not sent: its employees have no work email."
                ),
                "sticky": False,
            },
        }

    def action_send(self):
        """Publish and email individual shift(s) (Form Send / Publish button) (R10)."""
        if "4_completed" in self.mapped("state"):
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "message": _("The shift is already completed."),
                    "sticky": False,
                },
            }
        dated = self.filtered(lambda s: s.start_datetime and s.end_datetime)
        if not dated:
            raise UserError(_("Set start and end dates before publishing or sending shifts."))
        result = {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("The shift was published and sent."),
                "sticky": False,
            },
        }
        for slot in dated:
            had_email = bool(slot._get_employees_to_send_slot())
            if slot.state == "1_draft":
                slot.write({"state": "2_published", "publication_warning": False})
            elif slot.publication_warning:
                slot.write({"publication_warning": False})
            recipients = slot._get_employees_to_send_slot()
            slot._send_slot(recipients)
            if slot.employee_public_ids and not had_email:
                result = slot._get_slot_not_sent_message()
        return result

    def action_planning_publish_and_send(self):
        """Batch List/Kanban server action to publish and notify employees (R10)."""
        if not self:
            return True
        already_published = all(s.state == "2_published" for s in self)
        companies = self.mapped("company_id")
        start = min(s.start_datetime for s in self if s.start_datetime)
        end = max(s.end_datetime for s in self if s.end_datetime)
        for company in companies:
            company_slots = self.filtered(lambda s, c=company: s.company_id == c)
            snapshot = self.env["planning.planning"].sudo().create(
                {
                    "start_datetime": start,
                    "end_datetime": end,
                    "include_unassigned": True,
                    "company_id": company.id,
                }
            )
            for slot in company_slots:
                recipients = slot._get_employees_to_send_slot()
                if slot.state == "1_draft":
                    slot.write({"state": "2_published", "publication_warning": False})
                else:
                    slot.write({"publication_warning": False})
                slot._send_slot(recipients)
                if recipients:
                    snapshot._send_planning(employees=recipients)
        if already_published:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": _("No shift is left to publish and send."),
                    "sticky": False,
                },
            }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": _("The shifts were published and sent."),
                "sticky": False,
            },
        }

    def action_unpublish(self):
        """Revert published shifts with public employees back to Draft (R10)."""
        human_published = self.filtered(
            lambda s: s.state == "2_published" and s.employee_public_ids
        )
        if human_published:
            human_published.write({"state": "1_draft", "publication_warning": False})
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "success",
                    "message": _("The shifts were reset to draft."),
                    "sticky": False,
                },
            }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "warning",
                "message": _("No published shift with employees was selected."),
                "sticky": False,
            },
        }

    def action_unschedule(self) -> bool:
        """Move shift back to unscheduled side panel as Draft preserving allocated_hours."""
        self.with_context(
            planning_skip_recurrency=True,
            planning_keep_allocated_hours=True,
        ).write(
            {
                "start_datetime": False,
                "end_datetime": False,
                "resource_ids": [(5, 0, 0)],
                "recurrency_id": False,
                "state": "1_draft",
                "publication_warning": False,
            }
        )
        return True

    def action_plan_shift(self) -> bool:
        """Schedule an unscheduled shift onto today's 08:00-17:00 window from full-page Form."""
        tz_name = self.env.user.tz or "UTC"
        tz = ZoneInfo(tz_name)
        today = datetime.now(tz).date()
        start_local = datetime(today.year, today.month, today.day, 8, 0, tzinfo=tz)
        start_utc = start_local.astimezone(_UTC).replace(tzinfo=None)
        for slot in self:
            hrs = slot.allocated_hours or 8.0
            end_utc = start_utc + timedelta(hours=hrs)
            slot.write({"start_datetime": start_utc, "end_datetime": end_utc})
        return True

    def action_save_template(self) -> bool:
        """Create a reusable ``planning.slot.template`` from the shift's local hours and role."""
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        Template = self.env["planning.slot.template"]
        created = Template
        for slot in self:
            if not slot.start_datetime or not slot.end_datetime:
                raise UserError(_("Set start and end dates before saving a shift template."))
            ls = _as_utc(slot.start_datetime).astimezone(tz)
            le = _as_utc(slot.end_datetime).astimezone(tz)
            s_val = round(ls.hour + ls.minute / 60.0, 2)
            e_val = round(le.hour + le.minute / 60.0, 2)
            days = max(1, (le.date() - ls.date()).days + 1)
            existing = Template.search(
                [
                    ("start_time", "=", s_val),
                    ("end_time", "=", e_val),
                    ("duration_days", "=", days),
                    ("role_id", "=", slot.role_id.id or False),
                ],
                limit=1,
            )
            if not existing:
                created |= Template.create(
                    {
                        "start_time": s_val,
                        "end_time": e_val,
                        "duration_days": days,
                        "role_id": slot.role_id.id,
                        "company_id": slot.company_id.id,
                    }
                )
        return bool(created)

    # ------------------------------------------------------------------
    # Employee Self-Service Shift Actions (R5, R10)
    # ------------------------------------------------------------------
    def _get_current_user_employee(self, company):
        """Resolve the current user's employee for ``company`` (R8).

        A light user whose company is one of the shift company's companies gets an
        employee record created through the employee creation helper; an archived
        employee record asks an administrator to restore it; several records use the one
        matching the company, a single active record is reused, otherwise an error names
        the company.
        """
        user = self.env.user
        public_emps = (
            self.env["hr.employee.public"]
            .sudo()
            .with_context(active_test=False)
            .search([("user_id", "=", user.id)])
        )
        archived = public_emps.filtered(
            lambda e: not e.active and e.company_id == company
        )[:1]
        if archived:
            raise UserError(
                _(
                    "Your employee record in %(company)s is archived; ask an administrator "
                    "to restore it before claiming a shift.",
                    company=company.name,
                )
            )
        emps = user.employee_ids.sudo().filtered("active")
        comp_emp = emps.filtered(lambda e: e.company_id == company)[:1]
        if comp_emp:
            return comp_emp
        if len(emps) == 1:
            return emps
        if not emps and user.role == "light_user" and company in user.company_ids:
            # Light user: create the employee record on the fly in the shift company.
            employee = (
                user.sudo()
                .with_company(company)
                .with_context(allowed_company_ids=company.ids)
                .action_create_employee()
            )
            return employee.sudo()
        raise UserError(
            _(
                "No active employee profile found for your user in company %s. "
                "Ask for an active employee profile in this company.",
                company.name,
            )
        )

    def action_self_assign(self) -> bool:
        """Claim a future published Open Shift or colleague's Replacement Request."""
        for slot in self.sudo():
            if slot.state != "2_published":
                raise UserError(_("Only published shifts can be claimed."))
            if slot.is_past:
                raise UserError(_("Past shifts cannot be claimed."))
            emp = self._get_current_user_employee(slot.company_id)
            if not emp.resource_id:
                raise UserError(_("Your employee profile has no linked planning resource."))
            if emp in slot.employee_ids or emp.resource_id in slot.resource_ids:
                raise UserError(
                    _("You cannot assign yourself to an already assigned shift.")
                )

            is_open = not slot.resource_ids
            has_switch = bool(slot.switch_employee_ids)
            if not is_open and not has_switch:
                raise UserError(_("This shift is already assigned and not open for replacement."))

            prev_requesters = slot.switch_employee_ids
            new_res_ids = list(slot.resource_ids.ids)
            if has_switch:
                # Replace the requesting colleague(s) and their paired materials
                req_res_ids = set(prev_requesters.mapped("resource_id").ids)
                req_mat_ids = set(
                    prev_requesters.mapped("resource_id").get_materials_assigned_to_human_resources()
                )
                new_res_ids = [rid for rid in new_res_ids if rid not in (req_res_ids | req_mat_ids)]

            if emp.resource_id.id not in new_res_ids:
                new_res_ids.append(emp.resource_id.id)
            for mid in emp.resource_id.get_materials_assigned_to_human_resources():
                if mid not in new_res_ids:
                    new_res_ids.append(mid)

            slot.with_context(
                add_materials_assigned_to_employees=False,
                planning_skip_self_unassign_check=True,
            ).write(
                {
                    "resource_ids": [(6, 0, new_res_ids)],
                    "switch_employee_ids": [(5, 0, 0)],
                }
            )
            if prev_requesters:
                slot._notify_shift_reassigned(prev_requesters, emp)
        return True

    def action_self_unassign(self) -> bool:
        """Unassign current user when company policy is 'unassign' and deadline not passed."""
        for slot in self.sudo():
            if not slot.allow_self_unassign:
                raise UserError(_("Self-unassignment is disabled by company policy."))
            if slot.is_past:
                raise UserError(_("You cannot remove yourself from a past shift."))
            if slot.is_unassign_deadline_passed:
                raise UserError(_("The deadline to remove yourself from this shift has passed."))
            emp = self._get_current_user_employee(slot.company_id)
            if emp not in slot.employee_ids:
                raise AccessError(_("You can only remove yourself from your own shifts."))
            drop_ids = {emp.resource_id.id} | set(
                emp.resource_id.get_materials_assigned_to_human_resources()
            )
            kept = [rid for rid in slot.resource_ids.ids if rid not in drop_ids]
            slot.with_context(
                add_materials_assigned_to_employees=False,
                planning_skip_self_unassign_check=True,
            ).write({"resource_ids": [(6, 0, kept)]})
        return True

    def _get_self_unassign_error(self):
        """Return the message refusing a non-manager's self-unassignment, or ``False`` (R8)."""
        self.ensure_one()
        if not self.allow_self_unassign:
            return _(
                "The company does not allow employees to remove themselves from shifts."
            )
        if self.is_past:
            return _("You cannot remove yourself from a shift in the past.")
        if self.is_unassign_deadline_passed:
            return _(
                "The deadline to remove yourself from this shift has passed."
            )
        return False

    @api.onchange("resource_ids")
    def _onchange_resource_ids(self):
        """Warn a non-manager removing themselves from their shift (R8)."""
        if self.env.user.has_group("planning.group_planning_manager"):
            return
        origin = self._origin if self._origin else self
        if not origin or not origin.is_assigned_to_user:
            return
        try:
            my_emp = origin._get_current_user_employee(self.company_id or origin.company_id)
        except UserError:
            return
        my_res = my_emp.resource_id
        if my_res and my_res not in self.resource_ids:
            error = origin._get_self_unassign_error()
            if error:
                return {
                    "warning": {
                        "title": _("Self-unassignment not allowed"),
                        "message": error,
                    }
                }
        return None

    def action_switch_shift(self) -> bool:
        """Flag current user's future published shift for colleague replacement."""
        for slot in self.sudo():
            if slot.company_id.planning_employee_unavailabilities != "switch":
                raise UserError(_("Replacement requests are not enabled for this company."))
            if slot.state != "2_published" or slot.is_past:
                raise UserError(
                    _("You can only request a replacement for future published shifts.")
                )
            emp = self._get_current_user_employee(slot.company_id)
            if emp not in slot.employee_ids:
                raise AccessError(_("You can only request a replacement for your own shifts."))
            slot.write({"switch_employee_ids": [(4, emp.id)]})
        return True

    def action_cancel_switch(self) -> bool:
        """Withdraw current user's active replacement request."""
        for slot in self.sudo():
            emp = self._get_current_user_employee(slot.company_id)
            if emp not in slot.switch_employee_ids:
                raise AccessError(_("You have no active replacement request on this shift."))
            slot.write({"switch_employee_ids": [(3, emp.id)]})
        return True

    # ------------------------------------------------------------------
    # Availability Helpers for Copy Previous Week & Auto Plan
    # ------------------------------------------------------------------
    def _get_duration_based_day_shares(self, resources, start_dt, end_dt, allocated_hours=None):
        """Spread ``allocated_hours`` over the duration-based days covered by a shift.

        Returns ``{resource_id: {date: share}}``: each day receives a share of the
        allocated hours proportional to the hours that day allows (days fully covered by
        a leave offer 0). Flexible resources keep the same map shape as well: their
        shares are spread over their working days.
        """
        if not resources:
            return {}
        start_utc = _as_utc(start_dt)
        end_utc = _as_utc(end_dt)
        if allocated_hours is None:
            allocated_hours = max(0.0, (end_utc - start_utc).total_seconds() / 3600.0)
        resources = resources.sudo()
        dur_days = resources._planning_duration_based_days(start_utc, end_utc)
        hours_per_day = resources._get_planning_hours_per_day(start_utc, end_utc)
        result = {}
        for res in resources:
            if not dur_days.get(res.id):
                continue
            day_caps = {}
            for day in dur_days[res.id]:
                hours = hours_per_day.get(res.id, {}).get(day, 0.0)
                if hours > 0:
                    day_caps[day] = hours
            total = sum(day_caps.values())
            if total <= 0:
                result[res.id] = {}
                continue
            result[res.id] = {
                day: round(allocated_hours * (hours / total), 4)
                for day, hours in day_caps.items()
            }
        return result

    def _get_duration_based_remaining_hours(
        self, resources, start_dt, end_dt, exclude_slot_id=None
    ):
        """Remaining allowed hours per resource and day for duration-based days."""
        if not resources:
            return {}
        start_utc = _as_utc(start_dt)
        end_utc = _as_utc(end_dt)
        resources = resources.sudo()
        dur_days = resources._planning_duration_based_days(start_utc, end_utc)
        hours_per_day = resources._get_planning_hours_per_day(start_utc, end_utc)
        dom = [
            ("resource_ids", "in", resources.ids),
            ("start_datetime", "<", end_dt),
            ("end_datetime", ">", start_dt),
            ("company_id", "in", self.env.companies.ids),
        ]
        if exclude_slot_id:
            dom.append(("id", "!=", exclude_slot_id))
        overlapping = self.sudo().search(dom)
        result = {}
        for res in resources:
            if not dur_days.get(res.id):
                continue
            res_remaining = dict(hours_per_day.get(res.id, {}))
            for other in overlapping.filtered(lambda s, r=res: r in s.resource_ids):
                # Spread the existing shift's hours over the duration-based days it covers.
                other_shares = other._get_duration_based_day_shares(
                    other.resource_ids & res,
                    max(start_dt, other.start_datetime),
                    min(end_dt, other.end_datetime),
                    other.allocated_hours or 0.0,
                ).get(res.id, {})
                for day, share in other_shares.items():
                    if day in res_remaining:
                        res_remaining[day] -= share
            result[res.id] = res_remaining
        return result

    def _is_duration_based_overloaded(
        self, resource, start_dt, end_dt, allocated_hours=None, exclude_slot_id=None
    ):
        """True when a shift would exceed the remaining hours on any duration-based day."""
        resource = resource.sudo()
        shares = self._get_duration_based_day_shares(
            resource, start_dt, end_dt, allocated_hours
        ).get(resource.id, {})
        if not shares:
            # No day offers hours (leave / non-working days) -> reject.
            return True
        remaining = self._get_duration_based_remaining_hours(
            resource, start_dt, end_dt, exclude_slot_id=exclude_slot_id
        ).get(resource.id, {})
        for day, share in shares.items():
            if share > remaining.get(day, 0.0) + 1e-6:
                return True
        return False

    @api.model
    def _filter_available_resource_ids(
        self,
        resources,
        start_dt,
        end_dt,
        allocated_pct=100.0,
        exclude_slot_id=None,
        allocated_hours=None,
    ):
        """Return resource IDs working and under <= 100% load in [start_dt, end_dt]."""
        if not resources:
            return []
        start_utc = _as_utc(start_dt)
        end_utc = _as_utc(end_dt)
        work_ivs, _ = resources.sudo()._get_planning_valid_work_intervals(start_utc, end_utc)
        dur_days = resources.sudo()._planning_duration_based_days(start_utc, end_utc)
        dom = [
            ("resource_ids", "in", resources.ids),
            ("start_datetime", "<", end_dt),
            ("end_datetime", ">", start_dt),
            ("company_id", "in", self.env.companies.ids),
        ]
        if exclude_slot_id:
            dom.append(("id", "!=", exclude_slot_id))
        overlapping = self.sudo().search(dom)

        available = []
        for res in resources:
            if dur_days.get(res.id):
                # R3: duration-based days — spread the shift hours proportionally over the
                # covered days and reject any day where the share exceeds the remaining
                # allowance; a day fully covered by a leave offers no hours.
                raw_hours = max(0.0, (end_utc - start_utc).total_seconds() / 3600.0)
                shift_hours = allocated_hours if allocated_hours is not None else raw_hours
                if self._is_duration_based_overloaded(
                    res, start_dt, end_dt, shift_hours, exclude_slot_id=exclude_slot_id
                ):
                    continue
                available.append(res.id)
                continue
            is_flex = res._is_flexible() or res._is_fully_flexible()
            if not is_flex:
                ivs = work_ivs.get(res.id, Intervals())
                if _intervals_hours(ivs) <= 0.0:
                    continue
            # Sweep-line check for peak concurrent allocation percentage on this resource
            res_slots = overlapping.filtered(lambda s, r=res: r in s.resource_ids)
            events = [
                (start_dt, allocated_pct),
                (end_dt, -allocated_pct),
            ]
            for other in res_slots:
                ev_s = max(start_dt, other.start_datetime)
                ev_e = min(end_dt, other.end_datetime)
                if ev_s < ev_e:
                    pct = other.allocated_percentage or 100.0
                    events.append((ev_s, pct))
                    events.append((ev_e, -pct))
            events.sort(key=lambda item: (item[0], item[1]))
            running = 0.0
            exceeds = False
            for _ts, delta_pct in events:
                running += delta_pct
                if running > 100.001:
                    exceeds = True
                    break
            if not exceeds:
                available.append(res.id)
        return available

    # ------------------------------------------------------------------
    # Copy Previous Week & Rollback
    # ------------------------------------------------------------------
    @api.model
    def action_copy_previous_week(self, date_start_week, view_domain=None):
        """Copy uncopied non-recurring shifts from the prior 7-day window as Draft."""
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        target_start = fields.Datetime.to_datetime(date_start_week)
        if not target_start:
            return [[], []]
        prev_start = target_start - timedelta(days=7)
        prev_end = target_start

        dom = [
            ("recurrency_id", "=", False),
            ("was_copied", "=", False),
            ("start_datetime", ">=", prev_start),
            ("start_datetime", "<", prev_end),
            ("company_id", "in", self.env.companies.ids),
        ]
        if view_domain:
            # Strip date conditions on start_datetime / end_datetime from active domain
            cleaned = [
                leaf
                for leaf in view_domain
                if not (
                    isinstance(leaf, (list, tuple))
                    and len(leaf) == 3
                    and leaf[0] in ("start_datetime", "end_datetime")
                )
            ]
            if cleaned:
                dom = cleaned + dom

        sources = self.search(dom, order="start_datetime asc, id asc")
        if not sources:
            return [[], []]

        copied_ids = []
        source_ids = []
        for src in sources:
            # DST-preserving +7 day shift in user's timezone
            ls = _as_utc(src.start_datetime).astimezone(tz) + timedelta(days=7)
            le = _as_utc(src.end_datetime).astimezone(tz) + timedelta(days=7)
            ns = ls.astimezone(_UTC).replace(tzinfo=None)
            ne = le.astimezone(_UTC).replace(tzinfo=None)

            is_material_only = bool(src.resource_ids) and not src.employee_ids
            avail_ids = self._filter_available_resource_ids(
                src.resource_ids,
                ns,
                ne,
                src.allocated_percentage or 100.0,
                allocated_hours=src.allocated_hours or None,
            )
            if is_material_only and not avail_ids:
                # Material-only shift unavailable in target week -> skip
                continue

            new_slot = src.with_context(
                planning_skip_recurrency=True,
                add_materials_assigned_to_employees=False,
            ).copy(
                {
                    "start_datetime": ns,
                    "end_datetime": ne,
                    "resource_ids": [(6, 0, avail_ids)],
                    "state": "2_published" if (is_material_only and avail_ids) else "1_draft",
                    "was_copied": False,
                }
            )
            copied_ids.append(new_slot.id)
            source_ids.append(src.id)

        if source_ids:
            self.browse(source_ids).write({"was_copied": True})
        return [copied_ids, source_ids]

    @api.model
    def action_rollback_copy_previous_week(self, copied_ids, original_ids):
        if copied_ids:
            self.browse(copied_ids).exists().with_context(planning_skip_recurrency=True).unlink()
        if original_ids:
            self.browse(original_ids).exists().write({"was_copied": False})
        return True

    # ------------------------------------------------------------------
    # Auto Plan & Rollback
    # ------------------------------------------------------------------
    def _auto_plan_slots(self):
        """Assign open shifts in ``self`` to matching available resources (Default Role first)."""
        open_slots = self.filtered(
            lambda s: not s.resource_ids and s.start_datetime and s.end_datetime
        ).sorted(key=lambda s: (s.start_datetime, s.id))
        if not open_slots:
            return {}

        Resource = self.env["resource.resource"].sudo()
        all_resources = Resource.search(
            [
                ("active", "=", True),
                ("company_id", "in", self.env.companies.ids + [False]),
            ]
        )
        rollback_map = {}

        for slot in open_slots:
            # Build priority tiers: Tier 1 = default_role match, Tier 2 = role_ids match
            if slot.role_id:
                tier1 = list(
                    all_resources.filtered(lambda r, s=slot: r.default_role_id == s.role_id)
                )
                tier2 = list(
                    all_resources.filtered(
                        lambda r, s=slot: s.role_id in r.role_ids and r.default_role_id != s.role_id
                    )
                )
                if not tier1 and not tier2:
                    tier2 = list(
                        all_resources.filtered(lambda r: r.resource_type == "user" and r.role_ids)
                    )
            else:
                tier1 = list(all_resources.filtered(lambda r: r.resource_type == "user"))
                tier2 = []

            random.shuffle(tier1)
            random.shuffle(tier2)

            chosen = None
            for cand in tier1 + tier2:
                if self._filter_available_resource_ids(
                    cand,
                    slot.start_datetime,
                    slot.end_datetime,
                    slot.allocated_percentage or 100.0,
                    exclude_slot_id=slot.id,
                    allocated_hours=slot.allocated_hours or None,
                ):
                    chosen = cand
                    break

            if chosen:
                rollback_map[str(slot.id)] = {
                    "allocated_hours": slot.allocated_hours,
                    "allocated_percentage": slot.allocated_percentage,
                    "state": slot.state,
                }
                res_ids = [chosen.id] + chosen.get_materials_assigned_to_human_resources()
                slot.with_context(
                    planning_keep_allocated_hours=True,
                    add_materials_assigned_to_employees=False,
                ).write({"resource_ids": [(6, 0, list(dict.fromkeys(res_ids)))]})
        return rollback_map

    def auto_plan_id(self):  # form action
        """Form action menu Auto Plan for a single open shift."""
        rollback_map = self._auto_plan_slots()
        if not rollback_map:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "danger",
                    "message": _("No available resource matched this open shift."),
                    "sticky": False,
                },
            }
        return True

    @api.model
    def auto_plan_ids(self, view_domain=None):
        """Gantt/Calendar Auto Plan across dated Open Shifts matching ``view_domain``."""
        dom = list(view_domain or []) + [
            ("resource_ids", "=", False),
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
            ("company_id", "in", self.env.companies.ids),
        ]
        slots = self.search(dom, order="start_datetime asc, id asc")
        rollback_map = slots._auto_plan_slots()
        return {
            "assigned_ids": [int(k) for k in rollback_map],
            "rollback_map": rollback_map,
        }

    @api.model
    def action_rollback_auto_plan_ids(self, rollback_map):
        for sid_str, prev in (rollback_map or {}).items():
            slot = self.browse(int(sid_str)).exists()
            if slot:
                slot.with_context(
                    planning_keep_allocated_hours=True,
                    add_materials_assigned_to_employees=False,
                ).write(
                    {
                        "resource_ids": [(5, 0, 0)],
                        "allocated_hours": prev.get("allocated_hours", slot.allocated_hours),
                        "allocated_percentage": prev.get("allocated_percentage", 100.0),
                        "state": prev.get("state", "1_draft"),
                    }
                )
        return True

    # ------------------------------------------------------------------
    # Shift Split Tool (R6) & Unscheduled Side-Panel Assign (R7)
    # ------------------------------------------------------------------
    def split_pill(self, split_dt_str):
        """Split a multi-column pill at ``split_dt_str`` into two shifts; returns Undo payload."""
        self.ensure_one()
        split_dt = fields.Datetime.to_datetime(split_dt_str)
        if not split_dt or not self.start_datetime or not self.end_datetime:
            raise UserError(_("Cannot split an unscheduled shift."))
        if not (self.start_datetime < split_dt < self.end_datetime):
            raise UserError(_("Split boundary must fall strictly inside the shift range."))

        orig_vals = {
            "start_datetime": fields.Datetime.to_string(self.start_datetime),
            "end_datetime": fields.Datetime.to_string(self.end_datetime),
        }
        right_copy = self.with_context(
            planning_skip_recurrency=True,
            add_materials_assigned_to_employees=False,
        ).copy(
            {
                "start_datetime": split_dt,
                "end_datetime": self.end_datetime,
                "state": self.state,
            }
        )
        self.with_context(planning_skip_recurrency=True).write({"end_datetime": split_dt})
        return {
            "orig_id": self.id,
            "new_id": right_copy.id,
            "orig_vals": orig_vals,
        }

    @api.model
    def undo_split_shift(self, orig_id, new_id, orig_vals):
        orig = self.browse(int(orig_id)).exists()
        copy_rec = self.browse(int(new_id)).exists()
        if copy_rec:
            copy_rec.with_context(planning_skip_recurrency=True).unlink()
        if orig and orig_vals:
            orig.with_context(planning_skip_recurrency=True).write(orig_vals)
        return True

    @api.model
    def assign_slot(self, slot_id, start_str, stop_str, extra_vals=None):
        """Schedule an unscheduled side-panel shift onto a target cell/row (R7) with Undo info."""
        slot = self.browse(int(slot_id)).exists()
        if not slot:
            return {"ok": False}
        start_dt = fields.Datetime.to_datetime(start_str)
        stop_dt = fields.Datetime.to_datetime(stop_str)
        if not start_dt or not stop_dt or stop_dt <= start_dt:
            return {"ok": False}

        prev_allocated = slot.allocated_hours or 0.0
        target_hours = prev_allocated if prev_allocated > 0 else min(
            8.0, (stop_dt - start_dt).total_seconds() / 3600.0
        )
        prev_state = {
            "slot_id": slot.id,
            "allocated_hours": prev_allocated,
            "resource_ids": slot.resource_ids.ids,
            "role_id": slot.role_id.id,
            "remainder_id": False,
        }

        write_vals = dict(extra_vals or {})
        cell_hours = max(0.25, (stop_dt - start_dt).total_seconds() / 3600.0)
        partial = False
        remainder_id = False

        if target_hours < cell_hours:
            final_stop = start_dt + timedelta(hours=target_hours)
            write_vals["start_datetime"] = start_dt
            write_vals["end_datetime"] = final_stop
            write_vals["allocated_hours"] = target_hours
        elif target_hours > cell_hours:
            # Schedule what fits in this cell and create trailing unscheduled remainder shift
            write_vals["start_datetime"] = start_dt
            write_vals["end_datetime"] = stop_dt
            write_vals["allocated_hours"] = cell_hours
            rem_hours = round(target_hours - cell_hours, 4)
            rem = slot.with_context(
                planning_skip_recurrency=True,
                planning_keep_allocated_hours=True,
            ).copy(
                {
                    "start_datetime": False,
                    "end_datetime": False,
                    "resource_ids": [(5, 0, 0)],
                    "allocated_hours": rem_hours,
                    "state": "1_draft",
                }
            )
            remainder_id = rem.id
            prev_state["remainder_id"] = remainder_id
            partial = True
        else:
            write_vals["start_datetime"] = start_dt
            write_vals["end_datetime"] = stop_dt
            write_vals["allocated_hours"] = target_hours

        slot.with_context(
            planning_skip_recurrency=True,
            planning_keep_allocated_hours=True,
        ).write(write_vals)
        return {"ok": True, "partial": partial, "undo": prev_state}

    @api.model
    def undo_assign_slot(self, undo_data):
        if not undo_data:
            return False
        rem_id = undo_data.get("remainder_id")
        if rem_id:
            self.browse(int(rem_id)).exists().with_context(planning_skip_recurrency=True).unlink()
        slot = self.browse(int(undo_data["slot_id"])).exists()
        if slot:
            slot.with_context(
                planning_skip_recurrency=True,
                planning_keep_allocated_hours=True,
            ).write(
                {
                    "start_datetime": False,
                    "end_datetime": False,
                    "allocated_hours": undo_data.get("allocated_hours", 0.0),
                    "resource_ids": [(6, 0, undo_data.get("resource_ids") or [])],
                    "role_id": undo_data.get("role_id") or False,
                    "state": "1_draft",
                }
            )
        return True

    # ------------------------------------------------------------------
    # Multi-Create, Attention Highlighting, Calendar Unusual Days & PDF Print
    # ------------------------------------------------------------------
    @api.model
    def create_batch_from_calendar(self, vals_list: list[dict]) -> list[int]:
        """Create batch shifts from Calendar/Gantt multi-create skipping non-working days."""
        filtered = []
        Resource = self.env["resource.resource"].sudo()
        for vals in vals_list or []:
            s_dt = fields.Datetime.to_datetime(vals.get("start_datetime"))
            e_dt = fields.Datetime.to_datetime(vals.get("end_datetime"))
            res_ids = []
            for cmd in vals.get("resource_ids") or []:
                if isinstance(cmd, (list, tuple)) and cmd:
                    if cmd[0] == 6:
                        res_ids.extend(cmd[2])
                    elif cmd[0] == 4:
                        res_ids.append(cmd[1])
                elif isinstance(cmd, int):
                    res_ids.append(cmd)
            if not res_ids or not s_dt or not e_dt:
                filtered.append(vals)
                continue
            resources = Resource.browse(res_ids).exists()
            work_ivs, _ = resources._get_valid_work_intervals(_as_utc(s_dt), _as_utc(e_dt))
            if any(
                r._is_flexible()
                or r._is_fully_flexible()
                or _intervals_hours(work_ivs.get(r.id, Intervals())) > 0
                for r in resources
            ):
                filtered.append(vals)
        if not filtered:
            return []
        return self.create(filtered).ids

    @api.model
    def get_needs_attention_slot_ids(self, domain=None):
        """Return IDs of overlapping shifts and future replacement-requested shifts."""
        now = datetime.utcnow()
        slots = self.search(list(domain or []))
        flagged = slots.filtered(
            lambda s: (
                s.overlap_slot_count > 0
                or (s.switch_employee_ids and s.end_datetime and s.end_datetime >= now)
            )
        )
        return flagged.ids

    @api.model
    def get_unusual_days(self, date_from, date_to=None):
        """Mark company non-working days for the Calendar mini-datepicker."""
        cal = self.env.company.resource_calendar_id
        if not cal:
            return {}
        d_from = fields.Date.to_date(date_from)
        d_to = fields.Date.to_date(date_to) if date_to else d_from + timedelta(days=35)
        start_utc = datetime.combine(d_from, time.min, tzinfo=_UTC)
        end_utc = datetime.combine(d_to, time.max, tzinfo=_UTC)
        work_ivs = cal._work_intervals_batch(start_utc, end_utc)[False]
        working_dates = set()
        for iv_s, iv_e, _m in work_ivs:
            cur = iv_s.date()
            while cur <= iv_e.date():
                working_dates.add(cur)
                cur += timedelta(days=1)
        result = {}
        cur = d_from
        while cur <= d_to:
            result[cur.isoformat()] = cur not in working_dates
            cur += timedelta(days=1)
        return result

    @api.model
    def _print_planning_split_per_day(self, ls, le, week_date, wk_end, tz):
        """Split a multi-day shift per visible local day for the printed schedule (R4).

        Returns ``{date: (segment_start, segment_stop)}`` (in ``tz``): on a duration-based
        day the segment covers the whole day bounds intersected with the shift; on fixed
        days it follows the resource's calendar work intervals intersected with the shift.
        """
        self.ensure_one()
        d_first = max(week_date, ls.date())
        d_last = min(wk_end, le.date())
        if d_first > d_last:
            return {}
        span_start = ls.astimezone(_UTC)
        span_stop = le.astimezone(_UTC)
        resources = self.resource_ids.sudo()
        human = resources.filtered(lambda r: r.resource_type == "user")
        target = human or resources
        if target:
            work_ivs, _cal_ivs = target._get_planning_valid_work_intervals(
                span_start, span_stop
            )
            dur_days = target._planning_duration_based_days(span_start, span_stop)
        else:
            comp_cal = self.company_id.resource_calendar_id
            work_ivs = (
                {False: comp_cal._work_intervals_batch(span_start, span_stop)[False]}
                if comp_cal
                else {}
            )
            dur_days = {}
        result = {}
        day = d_first
        while day <= d_last:
            day_start = datetime.combine(day, time.min, tzinfo=tz)
            day_stop = datetime.combine(day, time.max, tzinfo=tz)
            seg_start = max(ls, day_start)
            seg_stop = min(le, day_stop)
            # Duration-based whole day: keep the shift intersection with the day window.
            is_duration_day = any(
                days.get(day) for days in dur_days.values()
            ) if dur_days else False
            if not is_duration_day and work_ivs:
                # Fixed day: follow the resource work intervals within the day.
                ivs_list = []
                for res_ivs in work_ivs.values():
                    for iv_start, iv_stop, _meta in res_ivs:
                        start = max(iv_start.astimezone(tz), seg_start)
                        stop = min(iv_stop.astimezone(tz), seg_stop)
                        if stop > start:
                            ivs_list.append((start, stop))
                if not ivs_list:
                    day += timedelta(days=1)
                    continue
                seg_start = min(s for s, _e in ivs_list)
                seg_stop = max(e for _s, e in ivs_list)
            if seg_stop > seg_start:
                result[day] = (seg_start, seg_stop)
            day += timedelta(days=1)
        return result

    @api.model
    def _print_planning_get_slot_title(self, slot, group_by=None):
        """Title of a printed shift: local start/end and, when the allocation is not 100%,
        the allocated duration in parentheses (R5)."""
        group_by = list(group_by or [])
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        start = _as_utc(slot.start_datetime).astimezone(tz) if slot.start_datetime else None
        end = _as_utc(slot.end_datetime).astimezone(tz) if slot.end_datetime else None
        times = ""
        if start and end:
            times = f"{start.strftime('%I:%M %p')} – {end.strftime('%I:%M %p')}"
        is_partial = (
            slot.allocated_percentage is not None
            and abs((slot.allocated_percentage or 0.0) - 100.0) > 0.5
        )
        duration = ""
        if is_partial:
            duration = f" ({_fmt_hours_short(slot.allocated_hours)})"
        names = ", ".join(
            slot.employee_public_ids.mapped("name")
        ) if slot.employee_public_ids else ", ".join(slot.resource_ids.sudo().mapped("name"))
        role_name = slot.role_id.name or ""
        if group_by and group_by[0] == "role_id":
            label = role_name or _("Shift")
        elif slot.resource_ids and names:
            label = names
            if not group_by and role_name:
                label = f"{names} - {role_name}"
        else:
            label = role_name or _("Shift")
        return f"{times}{duration} {label}".strip()

    @api.model
    def action_print_plannings(self, start_str, stop_str, group_by=None, domain=None):
        """Build weekly landscape grid payload and invoke ``planning.report_planning_slot``."""
        tz_name = self.env.user.tz or self.env.company.tz or "UTC"
        tz = ZoneInfo(tz_name)
        start_dt = fields.Datetime.to_datetime(start_str)
        stop_dt = fields.Datetime.to_datetime(stop_str)
        if not start_dt or not stop_dt:
            raise UserError(_("Select a valid week or month period before printing."))

        dom = list(domain or []) + [
            ("start_datetime", "<=", stop_dt),
            ("end_datetime", ">=", start_dt),
            ("start_datetime", "!=", False),
            ("end_datetime", "!=", False),
        ]
        slots = self.search(dom, order="start_datetime asc, id asc")
        if not slots:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": _("There are no shifts to print in this period."),
                    "sticky": False,
                },
            }

        start_day = _as_utc(start_dt).astimezone(tz).date()
        end_day = _as_utc(stop_dt).astimezone(tz).date()
        # Snap to week blocks (7 days per page)
        weeks = []
        week_date = start_day
        by_role = bool(group_by and group_by[0] == "role_id")

        while week_date <= end_day:
            wk_end = min(end_day, week_date + timedelta(days=6))
            days = [week_date + timedelta(days=i) for i in range((wk_end - week_date).days + 1)]
            iso_wk = week_date.isocalendar()[1]
            rows_map = defaultdict(lambda ds=days: {d.isoformat(): [] for d in ds})

            for slot in slots:
                ls = _as_utc(slot.start_datetime).astimezone(tz)
                le = _as_utc(slot.end_datetime).astimezone(tz)
                if le.date() < week_date or ls.date() > wk_end:
                    continue
                if by_role:
                    row_keys = [slot.role_id.name or _("Undefined Role")]
                elif slot.resource_ids:
                    row_keys = [
                        r.sudo().employee_id[:1].name or r.name for r in slot.resource_ids
                    ]
                else:
                    row_keys = [_("Open Shifts")]

                # R4: split multi-day shifts per visible day against the duration-based
                # whole days and the fixed work intervals of the shift's resources.
                split_days = slot._print_planning_split_per_day(ls, le, week_date, wk_end, tz)
                if not split_days:
                    d_first = max(week_date, ls.date())
                    d_last = min(wk_end, le.date())
                    split_days = {}
                    d_cur = d_first
                    while d_cur <= d_last:
                        seg_start = ls if d_cur == ls.date() else datetime.combine(
                            d_cur, time.min, tzinfo=tz
                        )
                        seg_stop = le if d_cur == le.date() else datetime.combine(
                            d_cur, time.max, tzinfo=tz
                        )
                        split_days[d_cur] = (seg_start, seg_stop)
                        d_cur += timedelta(days=1)
                for d_cur, (seg_start, seg_stop) in split_days.items():
                    if seg_start is None or seg_stop is None or seg_stop <= seg_start:
                        continue
                    t_start = seg_start.strftime("%I:%M %p")
                    t_end = seg_stop.strftime("%I:%M %p")
                    lbl = slot._print_planning_get_slot_title(slot, group_by)
                    entry = {
                        "label": f"{t_start} - {t_end} {lbl}".strip(),
                        "color": slot.color or 0,
                        "is_draft": slot.state == "1_draft",
                    }
                    for rk in row_keys:
                        rows_map[rk][d_cur.isoformat()].append(entry)

            first_labels = (_("Open Shifts"), _("Undefined Role"))
            sorted_rows = sorted(
                rows_map.items(),
                key=lambda kv: (0 if kv[0] in first_labels else 1, kv[0].lower()),
            )
            wk_span = f"{week_date.strftime('%b %-d')} - {wk_end.strftime('%b %-d, %Y')}"
            weeks.append(
                {
                    "title": f"Week {iso_wk}, {wk_span}",
                    "days": [
                        {"iso": d.isoformat(), "label": d.strftime("%a %-d")}
                        for d in days
                    ],
                    "rows": [
                        {
                            "label": rlabel,
                            "cells": [rcells[d.isoformat()] for d in days],
                        }
                        for rlabel, rcells in sorted_rows
                    ],
                }
            )
            week_date = wk_end + timedelta(days=1)

        report_action = self.env.ref("planning.report_planning_slot").with_context(
            allow_printing_planning_report=True
        ).report_action(
            slots.ids,
            data={"weeks": weeks, "title": _("Planning Schedule")},
            config=False,
        )
        return report_action

    # ------------------------------------------------------------------
    # Gantt Server Hooks (R9): get_gantt_data, Unavailability & Progress Bars
    # ------------------------------------------------------------------
    @api.model
    @api.readonly
    def get_gantt_data(
        self,
        domain,
        groupby,
        read_specification,
        limit=None,
        offset=0,
        unavailability_fields=None,
        progress_bar_fields=None,
        start_date=None,
        stop_date=None,
        scale=None,
    ):
        spec = dict(read_specification or {})
        spec.setdefault("display_name", {})
        spec.setdefault("recurrency_id", {"fields": {"display_name": {}}})
        spec.setdefault("repeat", {})
        spec.setdefault("allocated_percentage", {})
        spec.setdefault("can_edit", {})
        gantt_kwargs = {
            "domain": domain,
            "groupby": groupby,
            "read_specification": spec,
            "limit": limit,
            "offset": offset,
            "unavailability_fields": unavailability_fields,
            "progress_bar_fields": progress_bar_fields,
            "start_date": start_date,
            "stop_date": stop_date,
            "scale": scale,
        }
        res = super().get_gantt_data(**gantt_kwargs)
        # Attach metadata for resource row headers (avatar, job_title, material wrench, role count)
        res_ids = self._tl_group_value_ids(res.get("groups", []), "resource_ids")
        resources_info = {}
        duration_based_days = {}
        if res_ids:
            group_resources = self.env["resource.resource"].sudo().browse(res_ids).exists()
            for r in group_resources:
                emp = r.employee_id[:1]
                resources_info[str(r.id)] = {
                    "id": r.id,
                    "name": r.name,
                    "resource_type": r.resource_type,
                    "color": r.color or 0,
                    "job_title": r.job_title or "",
                    "default_role_name": r.default_role_id.name if r.default_role_id else "",
                    "role_count": len(r.role_ids),
                    "employee_id": emp.id if emp else False,
                    "is_fully_flexible": r._is_fully_flexible(),
                }
            # R2: duration-based day windows (UTC bounds) with their allowed hours.
            period_start = fields.Datetime.to_datetime(start_date) if start_date else False
            period_stop = fields.Datetime.to_datetime(stop_date) if stop_date else False
            if period_start and period_stop:
                start_utc = _as_utc(period_start)
                stop_utc = _as_utc(period_stop)
                dur_days = group_resources._planning_duration_based_days(start_utc, stop_utc)
                windows = group_resources._expand_planning_duration_based_days(start_utc, stop_utc)
                for r in group_resources:
                    if not dur_days.get(r.id):
                        continue
                    entries = []
                    for begin, stop, _meta in windows.get(r.id, Intervals()):
                        tz = ZoneInfo(r.tz or self.env.user.tz or "UTC")
                        day = begin.astimezone(tz).date()
                        hours = dur_days[r.id].get(day, {}).get("hours", 0.0)
                        entries.append(
                            [
                                fields.Datetime.to_string(
                                    begin.astimezone(_UTC).replace(tzinfo=None)
                                ),
                                fields.Datetime.to_string(
                                    stop.astimezone(_UTC).replace(tzinfo=None)
                                ),
                                hours,
                            ]
                        )
                    if entries:
                        duration_based_days[str(r.id)] = entries
        res["resources_info"] = resources_info
        res["duration_based_days"] = duration_based_days
        if res_ids and scale == "day":
            # R7: resource work locations on the day-view map, readable without HR
            # rights (elevated work-address lookup, with coordinates and full address).
            locations = {}
            for r in self.env["resource.resource"].sudo().browse(res_ids).exists():
                partner = r._get_work_location(company=r.company_id or self.env.company)
                if not (partner and (partner.partner_latitude or partner.partner_longitude)):
                    continue
                locations[str(r.id)] = {
                    "partner_id": partner.id,
                    "name": partner.display_name,
                    "latitude": partner.partner_latitude,
                    "longitude": partner.partner_longitude,
                    "address": ", ".join(
                        part
                        for part in [
                            partner.street,
                            partner.street2,
                            partner.zip,
                            partner.city,
                            partner.country_id.name if partner.country_id else False,
                        ]
                        if part
                    ),
                }
            res["resource_work_locations"] = locations
        return res

    @api.model
    def _gantt_unavailability(
        self, group_field, record_ids, period_start, period_stop, scale_name
    ):
        if group_field != "resource_ids" or not record_ids or not period_start or not period_stop:
            return {}
        start_utc = _as_utc(period_start)
        stop_utc = _as_utc(period_stop)
        min_gap_hours = 1.0 if scale_name in ("day", "week") else 12.0
        resources = self.env["resource.resource"].sudo().browse(record_ids).exists()
        work_ivs, _ = resources._get_planning_valid_work_intervals(start_utc, stop_utc)
        dur_days = resources._planning_duration_based_days(start_utc, stop_utc)
        leaves = resources._get_planning_leave_intervals(start_utc, stop_utc)
        full_span = Intervals([(start_utc, stop_utc, self.env["resource.calendar.attendance"])])

        unavail = {}
        for res in resources:
            if res._is_flexible() or res._is_fully_flexible():
                unavail[res.id] = []
                continue
            if dur_days.get(res.id):
                # R2: duration-based resources show only their leaves as unavailable; the
                # company calendar no longer hides the flexible hours of the day.
                off_ivs = leaves.get(res.id, Intervals())
                periods = []
                for s, e, _m in off_ivs:
                    if (e - s).total_seconds() / 3600.0 >= min_gap_hours:
                        s_naive = s.astimezone(_UTC).replace(tzinfo=None)
                        e_naive = e.astimezone(_UTC).replace(tzinfo=None)
                        periods.append(
                            {
                                "start": fields.Datetime.to_string(s_naive),
                                "stop": fields.Datetime.to_string(e_naive),
                            }
                        )
                unavail[res.id] = periods
                continue
            busy_work = work_ivs.get(res.id, Intervals())
            # Also clip to employee departure/contract bounds if present
            emp = res.employee_id[:1]
            if emp and getattr(emp, "departure_date", False):
                dep_end = datetime.combine(emp.departure_date, time.max, tzinfo=_UTC)
                if dep_end >= start_utc:
                    att = self.env["resource.calendar.attendance"]
                    valid_contract = Intervals([(start_utc, min(stop_utc, dep_end), att)])
                else:
                    valid_contract = Intervals()
                busy_work = busy_work & valid_contract
            off_ivs = full_span - busy_work
            periods = []
            for s, e, _m in off_ivs:
                if (e - s).total_seconds() / 3600.0 >= min_gap_hours:
                    s_naive = s.astimezone(_UTC).replace(tzinfo=None)
                    e_naive = e.astimezone(_UTC).replace(tzinfo=None)
                    periods.append(
                        {
                            "start": fields.Datetime.to_string(s_naive),
                            "stop": fields.Datetime.to_string(e_naive),
                        }
                    )
            unavail[res.id] = periods
        return unavail

    @api.model
    def _gantt_progress_bar(self, group_field, record_ids, period_start, period_stop):
        if not period_start or not period_stop:
            return {}
        start_utc = _as_utc(period_start)
        stop_utc = _as_utc(period_stop)
        slots = self.search(
            [
                ("start_datetime", "<=", period_stop),
                ("end_datetime", ">=", period_start),
                ("start_datetime", "!=", False),
                ("end_datetime", "!=", False),
                ("company_id", "in", self.env.companies.ids),
            ]
        )

        # Compute per-resource working capacity and planned hours
        Resource = self.env["resource.resource"].sudo()
        if group_field == "resource_ids":
            resources = Resource.browse(record_ids).exists() if record_ids else Resource
        elif group_field == "role_id":
            roles = self.env["planning.role"].sudo().browse(record_ids).exists()
            resources = roles.mapped("resource_ids") | slots.mapped("resource_ids").sudo()
        elif group_field == "department_id":
            resources = Resource.search([("employee_id.department_id", "in", record_ids)])
        else:
            return {}

        work_ivs, _ = resources._get_planning_valid_work_intervals(start_utc, stop_utc)
        dur_days = resources._planning_duration_based_days(start_utc, stop_utc)
        res_capacity = {}
        for r in resources:
            if r._is_fully_flexible():
                res_capacity[r.id] = 0.0
            elif r._is_flexible():
                days = max(1, (stop_utc.date() - start_utc.date()).days + 1)
                weeks_frac = days / 7.0
                res_capacity[r.id] = round((r.hours_per_week or 40.0) * weeks_frac, 2)
            elif dur_days.get(r.id):
                # R2: duration-based days contribute their allowed day hours.
                res_capacity[r.id] = round(
                    sum(
                        hours_per_day
                        for hours_per_day in resources._get_planning_hours_per_day(
                            start_utc, stop_utc
                        )
                        .get(r.id, {})
                        .values()
                    ),
                    2,
                )
            else:
                res_capacity[r.id] = round(_intervals_hours(work_ivs.get(r.id, Intervals())), 2)

        # Proportionally allocate multi-resource shifts across assigned resources within window
        planned_by_res = defaultdict(float)
        planned_by_role = defaultdict(float)
        planned_by_dept = defaultdict(float)
        total_planned = 0.0

        for slot in slots:
            ov_s = max(period_start, slot.start_datetime)
            ov_e = min(period_stop, slot.end_datetime)
            if ov_e <= ov_s:
                continue
            full_sec = max(1.0, (slot.end_datetime - slot.start_datetime).total_seconds())
            ratio = (ov_e - ov_s).total_seconds() / full_sec
            hrs = round((slot.allocated_hours or 0.0) * ratio, 4)
            total_planned += hrs
            if slot.role_id:
                planned_by_role[slot.role_id.id] += hrs
            if slot.department_id:
                planned_by_dept[slot.department_id.id] += hrs
            if slot.resource_ids:
                per_res = hrs / len(slot.resource_ids)
                for r in slot.resource_ids:
                    planned_by_res[r.id] += per_res

        bars = {}
        if group_field == "resource_ids":
            for r in resources:
                bars[r.id] = {
                    "value": round(planned_by_res.get(r.id, 0.0), 2),
                    "max_value": res_capacity.get(r.id, 0.0),
                    "is_fully_flexible": r._is_fully_flexible(),
                }
        elif group_field == "role_id":
            for role in self.env["planning.role"].sudo().browse(record_ids).exists():
                role_cap = sum(res_capacity.get(r.id, 0.0) for r in role.resource_ids)
                bars[role.id] = {
                    "value": round(planned_by_role.get(role.id, 0.0), 2),
                    "max_value": round(role_cap, 2),
                }
        elif group_field == "department_id":
            for dep_id in record_ids:
                dep_res = resources.filtered(
                    lambda r, did=dep_id: r.employee_id[:1].department_id.id == did
                )
                dep_cap = sum(res_capacity.get(r.id, 0.0) for r in dep_res)
                bars[dep_id] = {
                    "value": round(planned_by_dept.get(dep_id, 0.0), 2),
                    "max_value": round(dep_cap, 2),
                }

        total_cap = round(sum(res_capacity.values()), 2)
        if group_field == "resource_ids":
            visible_planned = sum(planned_by_res.get(r.id, 0.0) for r in resources)
        else:
            visible_planned = total_planned
        bars["__default"] = {
            "value": round(visible_planned, 2),
            "max_value": total_cap,
        }
        return bars
