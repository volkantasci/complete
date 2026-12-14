# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectTimesheetForecast(TransactionCase):
    """Timesheet & Planning bridge: progress, SQL analysis, RBAC & uninstall."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.hour_uom = cls.env.ref("uom.product_uom_hour")
        # A real analytic account keeps Community's allow_timesheets compute
        # from force-disabling timesheets on the fixture project.
        cls.analytic_plan = cls.env["account.analytic.plan"].create(
            {"name": "PTF Analytic Plan"}
        )
        cls.account = cls.env["account.analytic.account"].create(
            {
                "name": "PTF Account",
                "plan_id": cls.analytic_plan.id,
                "company_id": cls.company.id,
            }
        )
        cls.project = cls.env["project.project"].create(
            {"name": "PTF Project Alpha", "account_id": cls.account.id}
        )
        cls.task = cls.env["project.task"].create(
            {"name": "PTF Task One", "project_id": cls.project.id}
        )
        cls.subtask = cls.env["project.task"].create(
            {
                "name": "PTF Subtask One",
                "project_id": cls.project.id,
                "parent_id": cls.task.id,
            }
        )
        cls.marcus_user = cls._make_user("PTF Marcus", "ptf_marcus_test")
        cls.marcus = cls.env["hr.employee"].create(
            {"name": "PTF Marcus", "user_id": cls.marcus_user.id}
        )

    @classmethod
    def _make_user(cls, name, login, group_xmlids=("base.group_user",), **vals):
        groups = cls.env["res.groups"].browse(
            cls.env.ref(xid).id for xid in group_xmlids
        )
        return cls.env["res.users"].create(
            {
                "name": name,
                "login": login,
                "email": f"{login}@example.com",
                "group_ids": [(6, 0, groups.ids)],
                **vals,
            }
        )

    def _monday_of_this_week(self):
        today = date.today()
        return today - timedelta(days=today.weekday())

    def _published_shift(self, employee, start_day, end_day, hours=24.0, **vals):
        start = datetime(start_day.year, start_day.month, start_day.day, 0, 0, 0)
        end = datetime(end_day.year, end_day.month, end_day.day, 23, 59, 0)
        project_id = self.project.id
        return self.env["planning.slot"].create(
            {
                "project_id": project_id,
                "task_id": self.task.id,
                "resource_ids": [(6, 0, [employee.resource_id.id])],
                "start_datetime": start,
                "end_datetime": end,
                "allocated_hours": hours,
                "state": "2_published",
                **vals,
            }
        )

    # ------------------------------------------------------------------
    # A17: timesheet logging drives shift progress & project stat values
    # ------------------------------------------------------------------
    def test_17_shift_progress_and_project_stat_overrun(self):
        monday = self._monday_of_this_week()
        wednesday = monday + timedelta(days=2)
        project_id = self.project.id
        slot = self._published_shift(self.marcus, monday, wednesday)

        # 14h logged on the task (a sub-task line counts through child_of too).
        self.env["account.analytic.line"].create(
            {
                "name": "Work on task",
                "project_id": project_id,
                "task_id": self.subtask.id,
                "employee_id": self.marcus.id,
                "unit_amount": 14.0,
                "date": monday,
            }
        )
        self.assertEqual(slot.effective_hours, 14.0)
        self.assertAlmostEqual(slot.percentage_hours, 58.33, places=2)
        self.assertTrue(slot.allow_timesheets)

        encode_uom = self.project.timesheet_encode_uom_id
        planned_in_uom = round(
            self.project.total_forecast_time * self.hour_uom.factor / encode_uom.factor
        )
        effective_in_uom = round(self.project.total_timesheet_time)
        expected_stat = f"{effective_in_uom} / {planned_in_uom} {encode_uom.name}"
        self.assertEqual(self.project.stat_timesheet_value, expected_stat)
        self.assertAlmostEqual(self.project.stat_success_rate, 58.0, places=0)
        self.assertFalse(self.project.stat_extra_time_value)

        # Another 16h pushes the project past its forecast: overrun badge.
        self.env["account.analytic.line"].create(
            {
                "name": "More work",
                "project_id": project_id,
                "task_id": self.task.id,
                "employee_id": self.marcus.id,
                "unit_amount": 16.0,
                "date": monday,
            }
        )
        self.assertEqual(slot.effective_hours, 30.0)
        self.assertAlmostEqual(slot.percentage_hours, 125.0, places=2)
        self.assertIn("/", self.project.stat_timesheet_value)
        self.assertAlmostEqual(self.project.stat_success_rate, 125.0, places=0)
        self.assertEqual(self.project.stat_extra_time_value, "+25%")

    # ------------------------------------------------------------------
    # A18: SQL report daily proration, costs & variance
    # ------------------------------------------------------------------
    def _stable_past_window(self):
        """A full Mon-invariant 7-day window (days 8-14) always in the past."""
        today = date.today()
        if today.day >= 14:
            year, month = today.year, today.month
        else:
            previous_month_end = today.replace(day=1) - timedelta(days=1)
            year, month = previous_month_end.year, previous_month_end.month
        return date(year, month, 8), date(year, month, 14)

    def test_18_report_prorates_planned_hours_and_variances(self):
        win_start, win_end = self._stable_past_window()
        project_id = self.project.id
        # Custom calendar working Monday-to-Wednesday only; the remaining four
        # days of the window carry no attendance and must drop out.
        calendar = self.env["resource.calendar"].create({"name": "PTF Short Week"})
        calendar.write(
            {
                "attendance_ids": [(5, 0, 0)]
                + [
                    (
                        0,
                        0,
                        {
                            "dayofweek": dayofweek,
                            "hour_from": 8.0,
                            "hour_to": 16.0,
                        },
                    )
                    for dayofweek in ("0", "1", "2")
                ],
            }
        )
        analyst_user = self._make_user("PTF Analyst", "ptf_analyst_test")
        analyst = self.env["hr.employee"].create(
            {"name": "PTF Analyst", "user_id": analyst_user.id, "hourly_cost": 100.0}
        )
        analyst.write({"resource_calendar_id": calendar.id})
        slot_resource = analyst.resource_id
        self.assertEqual(slot_resource.calendar_id, calendar)

        start = datetime(win_start.year, win_start.month, win_start.day, 0, 0)
        end = datetime(win_end.year, win_end.month, win_end.day, 23, 59)
        slot = self.env["planning.slot"].create(
            {
                "project_id": project_id,
                "task_id": self.task.id,
                "resource_ids": [(6, 0, [slot_resource.id])],
                "start_datetime": start,
                "end_datetime": end,
                "allocated_hours": 24.0,
                "state": "2_published",
            }
        )
        # 14h logged inside the window (dates on or before today hold: the
        # window is always fully past by construction).
        self.env["account.analytic.line"].create(
            {
                "name": "Analysis work",
                "project_id": project_id,
                "task_id": self.task.id,
                "employee_id": analyst.id,
                "unit_amount": 14.0,
                "date": win_start + timedelta(days=1),
            }
        )
        # W4 step 1: logging the line recomputed the overlapping shift.
        self.assertAlmostEqual(slot.effective_hours, 14.0, places=2)

        Report = self.env["project.timesheet.forecast.report.analysis"]
        domain = [
            ("project_id", "=", self.project.id),
            ("entry_date", ">=", win_start),
            ("entry_date", "<=", win_end),
        ]
        forecast_rows = Report.search(domain + [("line_type", "=", "forecast")])
        # Seven consecutive days contain exactly one Monday, Tuesday and
        # Wednesday: 24h prorate to 8.0h ($800) over those three working days.
        self.assertEqual(len(forecast_rows), 3)
        for row in forecast_rows:
            self.assertAlmostEqual(row.planned_hours, 8.0, places=2)
            self.assertAlmostEqual(row.planned_costs, 800.0, places=2)
            self.assertAlmostEqual(row.difference, 8.0, places=2)
            self.assertTrue(row.is_published)
            self.assertEqual(row.employee_id, analyst)
        timesheet_rows = Report.search(domain + [("line_type", "=", "timesheet")])
        self.assertEqual(len(timesheet_rows), 1)
        ts_row = timesheet_rows
        self.assertAlmostEqual(ts_row.effective_hours, 14.0, places=2)
        self.assertAlmostEqual(ts_row.effective_costs, 1400.0, places=2)
        self.assertAlmostEqual(ts_row.difference, -14.0, places=2)
        self.assertTrue(ts_row.is_published)

        totals = Report._read_group(
            domain, ["line_type"], ["planned_hours:sum", "effective_hours:sum", "difference:sum"]
        )
        self.assertEqual(len(totals), 2)
        planned_sum = sum(row[1] for row in totals)
        effective_sum = sum(row[2] for row in totals)
        difference_sum = sum(row[3] for row in totals)
        self.assertAlmostEqual(planned_sum, 24.0, places=2)
        self.assertAlmostEqual(effective_sum, 14.0, places=2)
        self.assertAlmostEqual(difference_sum, 10.0, places=2)

        # formatted_read_group stays callable with the DESC date default.
        groups = Report.formatted_read_group(domain, ["entry_date:month"], [])
        self.assertTrue(groups)

        # An approved absence removes the day from the proration denominator:
        # the two remaining working days absorb the full 24h allocation. Pick
        # a Monday-to-Wednesday date so the leave always lands on a working day.
        leave_day = next(
            win_start + timedelta(days=offset)
            for offset in range(7)
            if (win_start + timedelta(days=offset)).weekday() <= 2
        )
        self.env["resource.calendar.leaves"].create(
            {
                "name": "PTF Day Off",
                "resource_id": slot_resource.id,
                "date_from": datetime(leave_day.year, leave_day.month, leave_day.day, 0, 0),
                "date_to": datetime(leave_day.year, leave_day.month, leave_day.day, 23, 59),
            }
        )
        forecast_rows = Report.search(domain + [("line_type", "=", "forecast")])
        self.assertEqual(len(forecast_rows), 2)
        for row in forecast_rows:
            self.assertAlmostEqual(row.planned_hours, 12.0, places=2)
            self.assertAlmostEqual(row.planned_costs, 1200.0, places=2)

    # ------------------------------------------------------------------
    # Recorded button action & project capacity bar
    # ------------------------------------------------------------------
    def test_recorded_button_and_project_progress_bar(self):
        monday = self._monday_of_this_week()
        wednesday = monday + timedelta(days=2)
        slot = self._published_shift(self.marcus, monday, wednesday)

        action = slot.action_open_timesheets()
        self.assertEqual(action["res_model"], "account.analytic.line")
        domain_leaves = {str(leaf[0]) for leaf in action["domain"]}
        self.assertIn("project_id", domain_leaves)
        self.assertIn("task_id", domain_leaves)
        self.assertIn("employee_id", domain_leaves)
        context = action.get("context") or {}
        self.assertEqual(context.get("default_project_id"), self.project.id)
        self.assertEqual(context.get("default_task_id"), self.task.id)
        self.assertEqual(context.get("default_employee_id"), self.marcus.id)
        self.assertTrue(context.get("default_date"))

        # The project grouping bar compares dated shift hours against the
        # project allocation (W4/S6 capacity bars).
        self.project.allocated_hours = 32.0
        bars = self.env["planning.slot"]._gantt_progress_bar(
            "project_id",
            [self.project.id],
            datetime(monday.year, monday.month, monday.day, 0, 0),
            datetime(wednesday.year, wednesday.month, wednesday.day, 23, 59),
        )
        self.assertIn(self.project.id, bars)
        self.assertAlmostEqual(bars[self.project.id]["value"], 24.0, places=2)
        self.assertAlmostEqual(bars[self.project.id]["max_value"], 32.0, places=2)

    # ------------------------------------------------------------------
    # A19: dual-group menu blacklist & multi-company report isolation
    # ------------------------------------------------------------------
    def test_19_menu_blacklist_and_company_isolation(self):
        menu = self.env.ref(
            "project_timesheet_forecast.menu_project_timesheet_forecast_report_analysis"
        )

        planner = self._make_user(
            "PTF Planner",
            "ptf_planner_test",
            ("base.group_user", "planning.group_planning_manager"),
        )
        # A Planning Manager without Timesheet Approver never loads the menu.
        blacklist = self.env(user=planner.id)["ir.ui.menu"]._load_menus_blacklist()
        self.assertIn(menu.id, blacklist)

        approver_group = self.env.ref("hr_timesheet.group_hr_timesheet_approver")
        planner.write({"group_ids": [(4, approver_group.id)]})
        blacklist = self.env(user=planner.id)["ir.ui.menu"]._load_menus_blacklist()
        self.assertNotIn(menu.id, blacklist)

        # F10: a dual-group user built WITHOUT project.group_project_user still
        # loads the menu and reads the report through the explicit approver /
        # planning-manager ACL rules instead of an AccessError.
        dual_user = self._make_user(
            "PTF Dual Reader",
            "ptf_dual_reader_test",
            (
                "base.group_user",
                "planning.group_planning_manager",
                "hr_timesheet.group_hr_timesheet_approver",
            ),
        )
        self.assertFalse(dual_user.has_group("project.group_project_user"))
        self.assertNotIn(
            menu.id,
            self.env(user=dual_user.id)["ir.ui.menu"]._load_menus_blacklist(),
        )
        dual_rows = self.env(user=dual_user.id)[
            "project.timesheet.forecast.report.analysis"
        ].search([])
        self.assertEqual(dual_rows._name, "project.timesheet.forecast.report.analysis")

        # Multi-company isolation: Company B users see none of Company A's rows.
        monday = self._monday_of_this_week()
        wednesday = monday + timedelta(days=2)
        self._published_shift(self.marcus, monday, wednesday)
        Report = self.env["project.timesheet.forecast.report.analysis"]
        self.assertTrue(Report.search([]), "sanity: analysis rows exist for the main company")

        company_b = self.env["res.company"].create({"name": "PTF Beta Company"})
        beta_user = self._make_user(
            "PTF Beta User",
            "ptf_beta_test",
            (
                "base.group_user",
                "project.group_project_user",
                "planning.group_planning_manager",
                "hr_timesheet.group_hr_timesheet_approver",
            ),
            company_id=company_b.id,
            company_ids=[(6, 0, [company_b.id])],
        )
        beta_rows = self.env(user=beta_user.id)[
            "project.timesheet.forecast.report.analysis"
        ].search([])
        self.assertFalse(beta_rows)

    # ------------------------------------------------------------------
    # View compilation of every view this module ships or inherits
    # ------------------------------------------------------------------
    def test_views_compile(self):
        expectations = [
            (
                "project_timesheet_forecast.view_project_timesheet_forecast_report_pivot",
                "pivot",
                "project.timesheet.forecast.report.analysis",
                "effective_hours",
            ),
            (
                "project_timesheet_forecast.view_project_timesheet_forecast_report_graph",
                "graph",
                "project.timesheet.forecast.report.analysis",
                "line_type",
            ),
            (
                "project_timesheet_forecast.view_project_timesheet_forecast_report_search",
                "search",
                "project.timesheet.forecast.report.analysis",
                "my_team",
            ),
            (
                "planning.complete_planning_slot_form",
                "form",
                "planning.slot",
                "action_open_timesheets",
            ),
            (
                "planning.complete_planning_slot_list",
                "list",
                "planning.slot",
                "effective_hours",
            ),
            (
                "planning.complete_planning_slot_gantt",
                "gantt",
                "planning.slot",
                "percentage_hours",
            ),
            (
                "planning.complete_planning_analysis_pivot",
                "pivot",
                "planning.analysis.report",
                "effective_hours",
            ),
        ]
        for xid, view_type, model_name, needle in expectations:
            with self.subTest(view=xid):
                view = self.env.ref(xid)
                loaded = self.env[model_name].get_view(view_id=view.id, view_type=view_type)
                self.assertIn(needle, loaded["arch"])

    # ------------------------------------------------------------------
    # Action, menu & saved filter wiring
    # ------------------------------------------------------------------
    def test_actions_menus_and_filters_wiring(self):
        action = self.env.ref(
            "project_timesheet_forecast.project_timesheet_forecast_report_action"
        )
        self.assertEqual(action.path, "timesheets-planning-analysis")
        self.assertEqual(action.view_mode, "pivot,graph")

        menu = self.env.ref(
            "project_timesheet_forecast.menu_project_timesheet_forecast_report_analysis"
        )
        self.assertEqual(menu.sequence, 15)
        self.assertEqual(menu.parent_id, self.env.ref("planning.planning_menu_reporting"))
        self.assertEqual(menu.action, action)

        favorite = self.env.ref(
            "project_timesheet_forecast.ir_filter_project_timesheet_forecast"
        )
        self.assertEqual(favorite.name, "Timesheet vs Planning")
        self.assertEqual(favorite.model_id, "project.timesheet.forecast.report.analysis")

        role_action = self.env.ref(
            "project_timesheet_forecast.project_timesheet_action_schedule_by_role"
        )
        self.assertEqual(role_action.path, "schedule-by-role")
        role_menu = self.env.ref("planning.planning_menu_schedule_by_role")
        self.assertEqual(role_menu.action, role_action)

    # ------------------------------------------------------------------
    # A20: uninstall hook restoration
    # ------------------------------------------------------------------
    def test_uninstall_hook_restores_by_role_menu(self):
        from odoo.addons.project_timesheet_forecast import _uninstall_hook

        menu = self.env.ref("planning.planning_menu_schedule_by_role")
        bridge_action = self.env.ref(
            "project_timesheet_forecast.project_timesheet_action_schedule_by_role"
        )
        base_action = self.env.ref("planning.planning_action_schedule_by_role")
        # Installed state: the menu points at the timesheet-aware action.
        self.assertEqual(menu.action, bridge_action)

        _uninstall_hook(self.env)

        self.assertEqual(menu.action, base_action)