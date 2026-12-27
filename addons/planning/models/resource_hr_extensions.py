# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import uuid
from collections import defaultdict
from datetime import datetime, time, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from odoo import _, api, fields, models
from odoo.addons.mail.tools.discuss import Store
from odoo.exceptions import UserError
from odoo.tools.intervals import Intervals
from odoo.tools.sql import column_exists, create_column


class CompletePlanningResource(models.Model):
    _inherit = "resource.resource"

    role_ids = fields.Many2many(
        comodel_name="planning.role",
        relation="resource_resource_planning_role_rel",
        column1="resource_resource_id",
        column2="planning_role_id",
        string="Roles",
        compute="_eval_resource_roles",
        store=True,
        readonly=False,
    )
    default_role_id = fields.Many2one(
        comodel_name="planning.role",
        string="Default Role",
        compute="_eval_primary_role",
        store=True,
        readonly=False,
        ondelete="set null",
    )
    assigned_employee_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Assigned To",
        ondelete="set null",
        domain="[('company_id', 'in', [company_id, False])]",
    )
    job_id = fields.Many2one(
        comodel_name="hr.job",
        related="employee_id.job_id",
        string="Job Position",
        store=True,
        readonly=True,
    )

    @api.depends("default_role_id")
    def _eval_resource_roles(self):
        for res in self:
            if res.default_role_id and res.default_role_id not in res.role_ids:
                res.role_ids |= res.default_role_id

    @api.depends("role_ids")
    def _eval_primary_role(self):
        for res in self:
            if res.default_role_id and res.default_role_id not in res.role_ids:
                res.default_role_id = res.role_ids[:1]
            elif not res.default_role_id and res.role_ids:
                res.default_role_id = res.role_ids[:1]

    @api.depends("name", "resource_type", "default_role_id.name", "job_title")
    @api.depends_context("show_job_title")
    def _compute_display_name(self):
        super()._compute_display_name()
        for res in self:
            # A user resource shows the public employee display name when the employee
            # name is available; otherwise the resource name is kept (R6).
            if res.resource_type == "user":
                public_emp = res.sudo().employee_id[:1]
                public_name = public_emp.name if public_emp else ""
                if public_name:
                    res.display_name = public_name
                if self.env.context.get("show_job_title") and res.job_title:
                    res.display_name = f"{res.display_name} ({res.job_title})"
            elif res.resource_type == "material" and res.default_role_id:
                if self.env.context.get("show_job_title"):
                    res.display_name = f"{res.name} ({res.default_role_id.name})"
                elif res.default_role_id:
                    res.display_name = f"{res.name}\t({res.default_role_id.name})"

    def _get_work_location(self, company=None):
        """Return the located work address of ``self`` (elevated employee read)."""
        self.ensure_one()
        company = company or self.company_id or self.env.company
        employee = self.sudo().employee_id[:1]
        candidates = []
        if employee:
            if employee.work_contact_id:
                candidates.append(employee.work_contact_id)
            if "address_id" in employee._fields and employee.address_id:
                candidates.append(employee.address_id)
            if (
                "work_location_id" in employee._fields
                and employee.work_location_id
                and "address_id" in employee.work_location_id._fields
                and employee.work_location_id.address_id
            ):
                candidates.append(employee.work_location_id.address_id)
        if company.partner_id:
            candidates.append(company.partner_id)
        for partner in candidates:
            if partner.partner_latitude or partner.partner_longitude:
                return partner.sudo()
        return candidates[0].sudo() if candidates else self.env["res.partner"]

    def _store_avatar_card_fields(self, res: Store.FieldList):
        super()._store_avatar_card_fields(res)
        res.extend(["color"])
        res.many("role_ids", ["name", "color"], predicate=lambda _rec: True)
        res.one("default_role_id", ["name", "color"], predicate=lambda _rec: True)

    @api.model_create_multi
    def create(self, vals_list):
        created = super().create(vals_list)
        if self.env.context.get("from_planning"):
            for res in created.filtered(
                lambda r: r.resource_type == "user" and not r.employee_id
            ):
                self.env["hr.employee"].sudo().create(
                    {
                        "name": res.name,
                        "resource_id": res.id,
                        "company_id": res.company_id.id,
                    }
                )
        return created

    def get_materials_assigned_to_human_resources(self) -> list[int]:
        """Return material resource IDs whose ``assigned_employee_id`` matches ``self``."""
        human_emps = self.sudo().filtered(lambda r: r.resource_type == "user").mapped("employee_id")
        if not human_emps:
            return []
        mats = (
            self.env["resource.resource"]
            .sudo()
            .search(
                [
                    ("resource_type", "=", "material"),
                    ("assigned_employee_id", "in", human_emps.ids),
                    ("active", "=", True),
                ]
            )
        )
        return mats.ids

    # ------------------------------------------------------------------
    # Planning work helpers (duration-based calendars, whole-day windows)
    # ------------------------------------------------------------------
    def _filter_planning_duration_based(self, start, end):
        """Return the resources of ``self`` that have at least one duration-based day over
        ``[start, end]`` (contract versions are honoured through the calendar validity)."""
        days_by_resource = self._planning_duration_based_days(start, end)
        result = self.env["resource.resource"]
        for resource in self:
            if days_by_resource.get(resource.id):
                result |= resource
        return result

    def _planning_duration_based_days(self, start, end):
        """Return ``{resource_id: {date: {'hours': float, 'attendance': attendance}}}`` for
        the duration-based days of each resource within ``[start, end]`` (days in the resource
        timezone). A calendar with fixed days is handled through ``_get_valid_work_intervals``."""
        assert start.tzinfo and end.tzinfo
        result = defaultdict(dict)
        for resource in self:
            validity = resource.sudo()._get_calendars_validity_within_period(start, end)
            if not validity.get(resource.id):
                continue
            tz = ZoneInfo(resource.tz or self.env.user.tz or "UTC")
            local_start = start.astimezone(tz).date()
            local_end = end.astimezone(tz).date()
            day = local_start
            while day <= local_end:
                for calendar, validity_ivs in validity.get(resource.id, {}).items():
                    if not calendar:
                        continue
                    day_w = Intervals(
                        [
                            (datetime.combine(day, time.min, tzinfo=tz),
                             datetime.combine(day, time.max, tzinfo=tz),
                             self.env["resource.calendar.attendance"])
                        ]
                    )
                    if not (validity_ivs & day_w):
                        continue
                    attendances = calendar._get_attendances_by_date(day, day).get(day)
                    if attendances and all(att.duration_based for att in attendances):
                        hours = sum(attendances.mapped("duration_hours"))
                        if hours > 0:
                            result[resource.id][day] = {
                                "hours": hours,
                                "attendance": attendances,
                            }
                        break
                day += timedelta(days=1)
        return result

    def _expand_planning_duration_based_days(self, start, end):
        """Whole-day windows (resource timezone) for duration-based days in ``[start, end]``.

        Returns ``{resource_id: Intervals}`` where each duration-based day is a separate
        interval running from the resource-timezone 00:00 to 23:59:59.999999 (days kept
        distinct), restricted to the days the calendar declares duration-based.
        """
        result = {}
        days_by_resource = self._planning_duration_based_days(start, end)
        for resource in self:
            days = days_by_resource.get(resource.id)
            if not days:
                continue
            tz = ZoneInfo(resource.tz or self.env.user.tz or "UTC")
            records = [
                (
                    datetime.combine(day, time.min, tzinfo=tz),
                    datetime.combine(day, time.max, tzinfo=tz),
                    meta["attendance"],
                )
                for day, meta in sorted(days.items())
            ]
            result[resource.id] = Intervals(records, keep_distinct=True)
        return result

    def _get_planning_leave_intervals(self, start, end):
        """Return leave intervals per resource.

        Leaves keep their own bounds (a partial leave only removes the covered hours);
        company filtering and resource/global leaves come from the calendar's
        ``_leave_intervals_batch``.
        """
        if not self:
            return {}
        result = defaultdict(Intervals)
        for calendar, resources in self.sudo().grouped("calendar_id").items():
            resources_per_tz = resources._get_resources_per_tz()
            leaves = (calendar or self.env["resource.calendar"])._leave_intervals_batch(
                start, end, resources_per_tz=resources_per_tz
            )
            for resource in resources:
                result[resource.id] |= leaves.get(resource.id, Intervals())
        return result

    def _get_planning_work_intervals(self, start, end, compute_leaves=True):
        """Planning counterpart of ``_get_valid_work_intervals``.

        Fixed and flexible resources keep their baseline work intervals; duration-based
        days get whole-day windows (one interval per declared duration-based day, kept
        distinct) minus their leaves. A calendar can mix duration-based and fixed days, so
        the duration-based day windows replace only the fixed intervals of the same day.
        Returns ``{resource_id: Intervals}``.
        """
        assert start.tzinfo and end.tzinfo
        work_ivs, _cal_ivs = self.sudo()._get_valid_work_intervals(
            start, end, compute_leaves=compute_leaves
        )
        day_windows = self._expand_planning_duration_based_days(start, end)
        leaves = (
            self._get_planning_leave_intervals(start, end) if compute_leaves else {}
        )
        result = defaultdict(Intervals)
        for resource in self:
            duration_ivs = day_windows.get(resource.id, Intervals())
            base_ivs = work_ivs.get(resource.id, Intervals())
            if duration_ivs:
                # Drop the fixed base intervals that fall on duration-based days, then add
                # the whole-day windows (minus leaves).
                keep_base = [
                    (b, e, m)
                    for b, e, m in base_ivs
                    if not duration_ivs.overlapping_with(
                        Intervals([(b, e, m)], keep_distinct=True)
                    )
                ]
                base_ivs = Intervals(keep_base, keep_distinct=True)
                res_ivs = duration_ivs
                if compute_leaves:
                    res_ivs = res_ivs - leaves.get(resource.id, Intervals())
                result[resource.id] |= res_ivs
            result[resource.id] |= base_ivs
        return result

    def _get_planning_valid_work_intervals(self, start, end):
        """Return ``(resource_work_intervals, calendar_work_intervals)`` for planning.

        Duration-based resources get their whole-day windows (minus leaves); other
        resources use the base work intervals. Calendar-level intervals keep the base
        computation.
        """
        assert start.tzinfo and end.tzinfo
        work_ivs, cal_ivs = self.sudo()._get_valid_work_intervals(start, end)
        planning_ivs = self._get_planning_work_intervals(start, end)
        for resource in self:
            if resource.id in planning_ivs:
                work_ivs[resource.id] = planning_ivs[resource.id]
            elif resource.id not in work_ivs:
                work_ivs[resource.id] = Intervals()
        return work_ivs, cal_ivs

    def _get_planning_work_hours(self, start, end):
        """Return the counted work hours per resource over ``[start, end]``.

        Fixed resources count their work intervals; flexible resources keep their weekly/
        daily envelope budget; duration-based days count their capped intervals (whole-day
        windows minus leaves, capped by the day's allowed hours).
        """
        assert start.tzinfo and end.tzinfo
        result = {}
        flexible = self.filtered(lambda r: r._is_flexible())
        flex_ivs = {}
        flex_day = {}
        flex_week = {}
        if flexible:
            flex_ivs, flex_day, flex_week = flexible._get_flexible_resource_valid_work_intervals(
                start, end
            )
        work_ivs = self._get_planning_work_intervals(start, end)
        day_windows = self._expand_planning_duration_based_days(start, end)
        dur_days = self._planning_duration_based_days(start, end)
        hours_per_day = self._get_planning_hours_per_day(start, end)
        for resource in self:
            if resource in flexible:
                result[resource.id] = resource._get_flexible_resource_work_hours(
                    flex_ivs.get(resource.id, Intervals()),
                    flex_day.get(resource.id, {}),
                    flex_week.get(resource.id, {}),
                )
                continue
            if dur_days.get(resource.id):
                # Duration-based days: their capped day hours (leaves applied); fixed days
                # of a mixed calendar are counted from their work intervals.
                res_hours = sum(hours_per_day.get(resource.id, {}).values())
                res_windows = day_windows.get(resource.id, Intervals())
                for begin, stop, _meta in work_ivs.get(resource.id, Intervals()) - res_windows:
                    res_hours += (stop - begin).total_seconds() / 3600.0
                result[resource.id] = round(res_hours, 4)
            else:
                result[resource.id] = round(
                    sum(
                        (stop - begin).total_seconds() / 3600.0
                        for begin, stop, _meta in work_ivs.get(resource.id, Intervals())
                    ),
                    4,
                )
        return result

    def _get_planning_hours_per_day(self, start, end):
        """Return the available hours per local day for each resource.

        Duration-based days contribute their allowed whole-day hours minus the hours
        covered by leaves (a full-day leave removes the whole day, a partial leave only its
        covered hours); flexible resources keep their daily budget; fixed resources count
        their work intervals per day; fully flexible resources have no budget.
        """
        assert start.tzinfo and end.tzinfo
        result = defaultdict(lambda: defaultdict(float))
        flexible = self.filtered(lambda r: r._is_flexible())
        flex_day = {}
        if flexible:
            _ivs, flex_day, _week = flexible._get_flexible_resource_valid_work_intervals(
                start, end
            )
        day_windows = self._expand_planning_duration_based_days(start, end)
        dur_days = self._planning_duration_based_days(start, end)
        leaves = self._get_planning_leave_intervals(start, end)
        work_ivs = self._get_planning_work_intervals(start, end)
        for resource in self:
            tz = ZoneInfo(resource.tz or self.env.user.tz or "UTC")
            if resource in flexible:
                if resource._is_fully_flexible():
                    continue
                for day, hours in flex_day.get(resource.id, {}).items():
                    result[resource.id][day] = hours
                continue
            res_day_windows = day_windows.get(resource.id, Intervals())
            if dur_days.get(resource.id):
                res_leaves = leaves.get(resource.id, Intervals())
                for begin, stop, _meta in res_day_windows:
                    day = begin.astimezone(tz).date()
                    cap = dur_days[resource.id].get(day, {}).get("hours", 0.0)
                    covered = 0.0
                    for l_begin, l_stop, _lm in res_leaves._items:
                        if l_stop <= begin or l_begin >= stop:
                            continue
                        covered += (
                            min(l_stop, stop) - max(l_begin, begin)
                        ).total_seconds() / 3600.0
                    result[resource.id][day] = max(0.0, cap - covered)
                # Fixed days of a mixed calendar keep their work-interval hours.
                for begin, stop, _meta in work_ivs.get(resource.id, Intervals()):
                    day = begin.astimezone(tz).date()
                    if day in dur_days[resource.id]:
                        continue
                    result[resource.id][day] += (stop - begin).total_seconds() / 3600.0
            else:
                for begin, stop, _meta in work_ivs.get(resource.id, Intervals()):
                    day = begin.astimezone(tz).date()
                    result[resource.id][day] += (stop - begin).total_seconds() / 3600.0
        return result

    def _get_planning_hours_per_week(self, start, end):
        """Return the available hours per week for flexible resources."""
        assert start.tzinfo and end.tzinfo
        result = defaultdict(dict)
        flexible = self.filtered(lambda r: r._is_flexible())
        if not flexible:
            return result
        _ivs, _day, week = flexible._get_flexible_resource_valid_work_intervals(start, end)
        for resource in flexible:
            result[resource.id] = dict(week.get(resource.id, {}))
        return result

    def _manage_archived_resources(self, cutoff_date=None):
        """Unassign ``self`` from shifts starting after cutoff and split straddling shifts (R8)."""
        if not self:
            return
        base_day = cutoff_date or fields.Date.today()
        cutoff_dt = datetime.combine(base_day + timedelta(days=1), time.min)
        Slot = self.env["planning.slot"].sudo().with_context(active_test=False)
        future_slots = Slot.search(
            [
                ("resource_ids", "in", self.ids),
                ("end_datetime", ">", cutoff_dt),
            ]
        )
        res_id_set = set(self.ids)
        for slot in future_slots:
            remaining_res = [rid for rid in slot.resource_ids.ids if rid not in res_id_set]
            if slot.start_datetime and slot.start_datetime < cutoff_dt:
                slot.with_context(planning_skip_recurrency=True).copy(
                    {
                        "start_datetime": cutoff_dt,
                        "end_datetime": slot.end_datetime,
                        "resource_ids": [(6, 0, remaining_res)],
                        "state": slot.state,
                    }
                )
                slot.with_context(planning_skip_recurrency=True).write({"end_datetime": cutoff_dt})
            else:
                slot.with_context(planning_skip_recurrency=True).write(
                    {"resource_ids": [(6, 0, remaining_res)]}
                )

    def action_archive(self) -> bool:
        self._manage_archived_resources(cutoff_date=fields.Date.today())
        return super().action_archive()

    def action_open_material_form(self) -> dict:
        self.ensure_one()
        view = self.env.ref("planning.complete_planning_material_form", raise_if_not_found=False)
        return {
            "type": "ir.actions.act_window",
            "res_model": "resource.resource",
            "res_id": self.id,
            "view_mode": "form",
            "views": [[view.id if view else False, "form"]],
            "target": "current",
        }


class CompletePlanningEmployee(models.Model):
    _inherit = "hr.employee"

    _employee_token_unique = models.Constraint(
        "UNIQUE(employee_token)",
        "Employee planning security token must be unique.",
    )

    default_planning_role_id = fields.Many2one(
        comodel_name="planning.role",
        related="resource_id.default_role_id",
        string="Default Planning Role",
        readonly=False,
        groups="hr.group_hr_user",
    )
    planning_role_ids = fields.Many2many(
        comodel_name="planning.role",
        related="resource_id.role_ids",
        string="Planning Roles",
        readonly=False,
        groups="hr.group_hr_user",
    )
    employee_token = fields.Char(
        string="Planning Security Token",
        default=lambda _rec: str(uuid.uuid4()),
        copy=False,
        groups="hr.group_hr_user",
    )
    has_slots = fields.Boolean(string="Has Planning Shifts", compute="_eval_has_slots")

    def _auto_init(self):
        if not column_exists(self.env.cr, "hr_employee", "employee_token"):
            create_column(self.env.cr, "hr_employee", "employee_token", "varchar")
            self.env.cr.execute("SELECT id FROM hr_employee WHERE employee_token IS NULL")
            for (emp_id,) in self.env.cr.fetchall():
                self.env.cr.execute(
                    "UPDATE hr_employee SET employee_token = %s WHERE id = %s",
                    (str(uuid.uuid4()), emp_id),
                )
        return super()._auto_init()

    def _eval_has_slots(self):
        Slot = self.env["planning.slot"].sudo()
        for emp in self:
            emp.has_slots = bool(
                emp.resource_id
                and Slot.search_count([("resource_ids", "in", emp.resource_id.ids)], limit=1)
            )

    def _ensure_employee_token(self):
        for emp in self.sudo():
            if not emp.employee_token:
                emp.employee_token = str(uuid.uuid4())

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("employee_token"):
                vals["employee_token"] = str(uuid.uuid4())
        return super().create(vals_list)

    def _planning_get_url(self, date_start=None, date_end=None):
        """Build authenticated backend URL into My Planning Gantt focused on the range."""
        self.ensure_one()
        base_url = self.env["ir.config_parameter"].sudo().get_str("web.base.url", "")
        action = self.env.ref("planning.planning_action_open_shift", raise_if_not_found=False)
        path = f"/odoo/action-{action.id}" if action else "/odoo/my-planning"
        params = {}
        if date_start:
            params["date_start"] = str(date_start)
        if date_end:
            params["date_end"] = str(date_end)
        query = f"?{urlencode(params)}" if params else ""
        return f"{base_url}{path}{query}"

    def action_view_planning(self) -> dict:
        self.ensure_one()
        act = self.env["ir.actions.actions"]._for_xml_id(
            "planning.planning_action_schedule_by_resource"
        )
        act["domain"] = [("resource_ids", "in", self.resource_id.ids)]
        act["context"] = {
            "default_resource_ids": self.resource_id.ids,
            "search_default_group_by_resource": 1,
        }
        return act


class CompletePlanningEmployeePublic(models.Model):
    _inherit = "hr.employee.public"

    has_slots = fields.Boolean(string="Has Planning Shifts", compute="_eval_public_has_slots")

    def _eval_public_has_slots(self):
        Slot = self.env["planning.slot"].sudo()
        for emp in self:
            emp.has_slots = bool(
                emp.resource_id
                and Slot.search_count([("resource_ids", "in", emp.resource_id.ids)], limit=1)
            )

    def action_view_planning(self) -> dict:
        self.ensure_one()
        # Elevated access so a planning user without HR rights sees the employee's
        # shifts across companies from the directory (R6/R13).
        act = self.env["ir.actions.actions"].sudo()._for_xml_id(
            "planning.planning_action_schedule_by_resource"
        )
        act["domain"] = [("resource_ids", "in", self.resource_id.ids)]
        act["context"] = {"search_default_group_by_resource": 1}
        return act


class CompletePlanningDeparture(models.Model):
    _inherit = "hr.employee.departure"

    def action_register(self) -> bool:
        res = super().action_register()
        for dep in self:
            emp = dep.employee_id
            if emp and emp.resource_id:
                emp.resource_id.sudo()._manage_archived_resources(
                    cutoff_date=dep.departure_date or fields.Date.today()
                )
        return res


class CompletePlanningCompany(models.Model):
    _inherit = "res.company"

    _planning_self_unassign_days_before_positive = models.Constraint(
        "CHECK(planning_self_unassign_days_before >= 0)",
        "Self-unassignment lead time cannot be negative.",
    )

    planning_generation_interval = fields.Integer(
        string="Recurring Horizon", default=6, required=True
    )
    planning_employee_unavailabilities = fields.Selection(
        string="Shift Changes",
        selection=[
            ("switch", "Request a replacement"),
            ("unassign", "Remove themselves from shifts"),
        ],
        default="switch",
        required=True,
    )
    planning_self_unassign_days_before = fields.Integer(string="Days Before Shift Start", default=0)
    field_service_travel_fees = fields.Boolean(string="Travel Fees", default=False)


class CompletePlanningSettings(models.TransientModel):
    _inherit = "res.config.settings"

    planning_generation_interval = fields.Integer(
        string="Recurring Horizon",
        related="company_id.planning_generation_interval",
        readonly=False,
    )
    planning_employee_unavailabilities = fields.Selection(
        string="Shift Changes",
        related="company_id.planning_employee_unavailabilities",
        readonly=False,
    )
    planning_self_unassign_days_before = fields.Integer(
        string="Days Before Shift Start",
        related="company_id.planning_self_unassign_days_before",
        readonly=False,
    )
    field_service_travel_fees = fields.Boolean(
        string="Travel Fees",
        related="company_id.field_service_travel_fees",
        readonly=False,
    )
    group_field_service_allow_geolocation = fields.Boolean(
        string="Geolocation",
        implied_group="planning.group_field_service_allow_geolocation",
    )
    group_field_service_allow_customer_report = fields.Boolean(
        string="Customer Report",
        implied_group="planning.group_field_service_allow_customer_report",
    )
    group_field_service_allow_material = fields.Boolean(
        string="Products",
        implied_group="planning.group_field_service_allow_material",
    )
    group_field_service_hide_price = fields.Boolean(
        string="Hide prices on customer report",
        implied_group="planning.group_field_service_hide_price",
    )
    group_field_service_allow_quotations = fields.Boolean(
        string="Quotations",
        implied_group="planning.group_field_service_allow_quotations",
    )
    group_field_service_allow_customer_ratings = fields.Boolean(
        string="Customer Ratings",
        implied_group="planning.group_field_service_allow_customer_ratings",
    )
    group_field_service_allow_equipment = fields.Boolean(
        string="Equipment",
        implied_group="planning.group_field_service_allow_equipment",
    )
    module_planning_field_service = fields.Boolean(
        string="Field Service",
    )
    module_planning_field_service_worksheet = fields.Boolean(
        string="Field Service Reports"
    )
    module_planning_field_service_sale_timesheet = fields.Boolean(
        string="Field Service Billing"
    )


class CompletePlanningReportGuard(models.Model):
    _inherit = "ir.actions.report"

    def create_action(self) -> bool:
        for rec in self:
            if rec.report_name == "planning.slot_report":
                raise UserError(
                    _(
                        "The Planning schedule PDF cannot be attached to the generic Print menu. "
                        "Use the Print button inside Planning Gantt or Calendar views instead."
                    )
                )
        return super().create_action()

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None) -> tuple:
        report = self._get_report(report_ref)
        if report.report_name == "planning.slot_report" and not (
            self.env.context.get("allow_printing_planning_report")
            or (data and data.get("weeks"))
        ):
            raise UserError(
                _(
                    "Print schedules using the Print action from the Planning Gantt or Calendar "
                    "toolbar so the selected date range and grid layout are prepared."
                )
            )
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)


class CompletePlanningMenu(models.Model):
    _inherit = "ir.ui.menu"

    def _load_menus_blacklist(self):
        hidden = super()._load_menus_blacklist()
        if self.env.user.has_group("planning.group_planning_manager"):
            all_menu = self.env.ref("planning.planning_menu_all_planning", raise_if_not_found=False)
            if all_menu:
                hidden.append(all_menu.id)
        return hidden


class CompletePlanningGroups(models.Model):
    _inherit = "res.groups"

    @api.model
    def _get_light_group_xmlids(self):
        groups = super()._get_light_group_xmlids()
        if isinstance(groups, set):
            return groups | {"planning.group_planning_user"}
        if isinstance(groups, list):
            if "planning.group_planning_user" not in groups:
                return [*groups, "planning.group_planning_user"]
            return groups
        return groups
