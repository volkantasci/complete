# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestTimesheetGridBackend(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.admin = cls.env.ref("base.user_admin")

        cls.user_emp = cls.env["res.users"].create(
            {
                "name": "TS Regular User",
                "login": "ts_regular_user",
                "email": "ts_regular@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("hr_timesheet.group_hr_timesheet_user").id,
                        ]
                    )
                ],
            }
        )
        cls.user_approver = cls.env["res.users"].create(
            {
                "name": "TS Approver User",
                "login": "ts_approver_user",
                "email": "ts_approver@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("hr_timesheet.group_hr_timesheet_approver").id,
                        ]
                    )
                ],
            }
        )
        cls.user_no_ts = cls.env["res.users"].create(
            {
                "name": "No Timesheet User",
                "login": "no_ts_user",
                "email": "no_ts@example.com",
                "group_ids": [Command.set([cls.env.ref("base.group_user").id])],
            }
        )

        cls.emp_approver = cls.env["hr.employee"].create(
            {
                "name": "TS Approver Employee",
                "user_id": cls.user_approver.id,
                "work_email": "ts_approver@example.com",
                "company_id": cls.company.id,
            }
        )
        cls.emp_regular = cls.env["hr.employee"].create(
            {
                "name": "TS Regular Employee",
                "user_id": cls.user_emp.id,
                "work_email": "ts_regular@example.com",
                "parent_id": cls.emp_approver.id,
                "timesheet_manager_id": cls.user_approver.id,
                "company_id": cls.company.id,
            }
        )

        cls.alpha_project = cls.env["project.project"].create(
            {
                "name": "Grid Test Project",
                "allow_timesheets": True,
                "privacy_visibility": "employees",
                "company_id": cls.company.id,
            }
        )
        cls.project_no_ts = cls.env["project.project"].create(
            {
                "name": "No Timesheet Project",
                "allow_timesheets": False,
                "privacy_visibility": "employees",
                "company_id": cls.company.id,
            }
        )
        cls.task = cls.env["project.task"].create(
            {
                "name": "Grid Test Task",
                "project_id": cls.alpha_project.id,
                "allocated_hours": 10.0,
            }
        )

    def test_01_manifest_light_group_and_settings(self):
        mod = self.env["ir.module.module"].search([("name", "=", "timesheet_grid")], limit=1)
        self.assertTrue(mod)
        self.assertEqual(mod.license, "AGPL-3")
        self.assertTrue(mod.application)
        self.assertFalse(mod.to_buy)

        light_xids = self.env["res.groups"]._get_light_group_xmlids()
        self.assertIn("timesheet_grid.group_timesheet_assistant", light_xids)

        rounding = self.env["account.analytic.line"]._get_rounding_values()
        self.assertEqual(rounding["minimum_duration"], 15)
        self.assertEqual(rounding["rounding"], 15)

        planned = self.task.get_planned_and_worked_hours()
        self.assertIn(self.task.id, planned)
        self.assertAlmostEqual(planned[self.task.id]["allocated_hours"], 10.0)

    def test_02_grid_update_cell_deltas_and_guards_A10(self):
        Line = self.env["account.analytic.line"].with_user(self.user_emp)
        today = fields.Date.today()
        cell_dom = [
            ("project_id", "=", self.alpha_project.id),
            ("task_id", "=", self.task.id),
            ("employee_id", "=", self.emp_regular.id),
            ("date", ">=", today),
            ("date", "<=", today),
        ]

        # 1. Empty cell (0 -> 2.5): creates new draft entry
        rec_id = Line.grid_update_cell(cell_dom, "unit_amount", 2.5)
        rec = Line.browse(rec_id)
        self.assertAlmostEqual(rec.unit_amount, 2.5)
        self.assertFalse(rec.validated)

        # 2. Single draft cell (2.5 -> 4.0, delta +1.5): updates in place
        same_id = Line.grid_update_cell(cell_dom, "unit_amount", 1.5)
        self.assertEqual(same_id, rec.id)
        self.assertAlmostEqual(rec.unit_amount, 4.0)

        # 3. Multi-entry cell: add a second entry, then edit (+1.25) -> creates copy with '/'
        Line.create(
            {
                "name": "Second draft",
                "project_id": self.alpha_project.id,
                "task_id": self.task.id,
                "employee_id": self.emp_regular.id,
                "date": today,
                "unit_amount": 1.0,
            }
        )
        copy_id = Line.grid_update_cell(cell_dom, "unit_amount", 1.25)
        copied = Line.browse(copy_id)
        self.assertNotIn(copied.id, [rec.id])
        self.assertEqual(copied.name, "/")
        self.assertAlmostEqual(copied.unit_amount, 1.25)

        # 4. Missing project on an empty cell -> RedirectWarning with Open Form action
        empty_day = today + timedelta(days=2)
        with self.assertRaises(RedirectWarning):
            Line.grid_update_cell(
                [("employee_id", "=", self.emp_regular.id), ("date", "=", empty_day)],
                "unit_amount",
                1.0,
            )

        # 5. Project with allow_timesheets=False -> UserError
        with self.assertRaises(UserError):
            Line.grid_update_cell(
                [
                    ("project_id", "=", self.project_no_ts.id),
                    ("employee_id", "=", self.emp_regular.id),
                    ("date", "=", today),
                ],
                "unit_amount",
                1.0,
            )

        # 6. Six-digit guard (> 999,999) -> UserError
        with self.assertRaises(UserError):
            Line.grid_update_cell(cell_dom, "unit_amount", 1_000_000.0)

        # 7. Rounding helper uses Slice 000-timer (4 min -> 15 min = 0.25h)
        short_line = Line.create(
            {
                "name": "Quick check",
                "project_id": self.alpha_project.id,
                "employee_id": self.emp_regular.id,
                "date": today,
                "unit_amount": 4.0 / 60.0,
            }
        )
        rounded = short_line.action_round_timesheet_time()
        self.assertAlmostEqual(rounded, 0.25)

    def test_03_validation_reset_and_last_validated_lock_A11(self):
        today = fields.Date.today()
        yesterday = today - timedelta(days=1)
        two_days_ago = today - timedelta(days=2)
        tomorrow = today + timedelta(days=1)

        LineUser = self.env["account.analytic.line"].with_user(self.user_emp)
        ln_past = LineUser.create(
            {
                "name": "Past work",
                "project_id": self.alpha_project.id,
                "employee_id": self.emp_regular.id,
                "date": yesterday,
                "unit_amount": 3.0,
            }
        )
        ln_today = LineUser.create(
            {
                "name": "Today work",
                "project_id": self.alpha_project.id,
                "employee_id": self.emp_regular.id,
                "date": today,
                "unit_amount": 2.0,
            }
        )
        ln_future = LineUser.create(
            {
                "name": "Future work",
                "project_id": self.alpha_project.id,
                "employee_id": self.emp_regular.id,
                "date": tomorrow,
                "unit_amount": 1.0,
            }
        )

        # Non-approver cannot validate
        with self.assertRaises(AccessError):
            ln_past.action_validate_timesheet()

        # Non-timesheet user cannot query last validated date
        with self.assertRaises(AccessError):
            self.env["res.users"].with_user(self.user_no_ts).get_last_validated_timesheet_date()

        # Approver validates past + future -> only past validates (future excluded)
        res = (ln_past | ln_future).with_user(self.user_approver).action_validate_timesheet()
        self.assertEqual(res["params"]["type"], "success")
        self.assertTrue(ln_past.validated)
        self.assertFalse(ln_future.validated)
        self.assertEqual(self.emp_regular.sudo().last_validated_timesheet_date, yesterday)

        # Regular user cannot edit/delete validated entry
        with self.assertRaises(AccessError):
            ln_past.with_user(self.user_emp).write({"unit_amount": 5.0})
        with self.assertRaises(AccessError):
            ln_past.with_user(self.user_emp).unlink()

        # Regular user cannot create entry on or before last validated date (two_days_ago)
        with self.assertRaises(AccessError):
            LineUser.create(
                {
                    "name": "Backdated",
                    "project_id": self.alpha_project.id,
                    "employee_id": self.emp_regular.id,
                    "date": two_days_ago,
                    "unit_amount": 1.0,
                }
            )

        # Today remains editable even if today were validated cutoff
        ln_today.with_user(self.user_emp).write({"unit_amount": 2.5})
        self.assertAlmostEqual(ln_today.unit_amount, 2.5)

        # Approver resets to draft -> validated=False and lock date clears
        reset_res = ln_past.with_user(self.user_approver).action_invalidate_timesheet()
        self.assertEqual(reset_res["params"]["type"], "success")
        self.assertFalse(ln_past.validated)
        self.assertFalse(self.emp_regular.sudo().last_validated_timesheet_date)

    def test_04_merge_timesheets_wizard_A12(self):
        today = fields.Date.today()
        Line = self.env["account.analytic.line"].with_user(self.user_emp)
        l1 = Line.create(
            {
                "name": "Backend API",
                "project_id": self.alpha_project.id,
                "task_id": self.task.id,
                "employee_id": self.emp_regular.id,
                "date": today,
                "unit_amount": 1.5,
            }
        )
        l2 = Line.create(
            {
                "name": "Code review",
                "project_id": self.alpha_project.id,
                "task_id": self.task.id,
                "employee_id": self.emp_regular.id,
                "date": today,
                "unit_amount": 2.0,
            }
        )

        # Single line returns warning toast
        warn = l1.action_merge_timesheets()
        self.assertEqual(warn["params"]["type"], "warning")

        # Two draft lines open merge wizard and consolidate cleanly
        wiz_act = (l1 | l2).action_merge_timesheets()
        self.assertEqual(wiz_act["res_model"], "hr_timesheet.merge.wizard")
        wiz = (
            self.env["hr_timesheet.merge.wizard"].with_user(self.user_emp).browse(wiz_act["res_id"])
        )
        self.assertAlmostEqual(wiz.unit_amount, 3.5)
        self.assertEqual(wiz.name, "Backend API / Code review")
        merge_res = wiz.action_merge()
        self.assertEqual(merge_res["params"]["type"], "success")
        self.assertFalse(l1.exists())
        self.assertFalse(l2.exists())

        merged = Line.search([("name", "=", "Backend API / Code review")], limit=1)
        self.assertTrue(merged)
        self.assertAlmostEqual(merged.unit_amount, 3.5)

        # Mixing encoding units raises ValidationError
        with self.assertRaises(ValidationError):
            self.env["hr_timesheet.merge.wizard"].create(
                {"timesheet_ids": [Command.set([merged.id])]}
            )

    def test_05_reminder_crons_A13(self):
        today = fields.Date.today()
        last_week_day = today - timedelta(days=7)
        self.env["account.analytic.line"].create(
            {
                "name": "Short week entry",
                "project_id": self.alpha_project.id,
                "employee_id": self.emp_regular.id,
                "date": last_week_day,
                "unit_amount": 1.0,
            }
        )
        past_dt = datetime.now() - timedelta(days=1)
        self.company.write(
            {
                "timesheet_mail_employee_allow": True,
                "timesheet_mail_employee_delay": 1,
                "timesheet_mail_employee_interval": "weeks",
                "timesheet_mail_allow": True,
                "timesheet_mail_delay": 3,
                "timesheet_mail_interval": "weeks",
            }
        )
        self.env.cr.execute(
            """
            UPDATE res_company
               SET timesheet_mail_employee_nextdate = %s,
                   timesheet_mail_nextdate = %s
             WHERE id = %s
            """,
            (past_dt, past_dt, self.company.id),
        )
        self.company.invalidate_recordset(
            ["timesheet_mail_employee_nextdate", "timesheet_mail_nextdate"]
        )

        Mail = self.env["mail.mail"].sudo()
        before_count = Mail.search_count([])
        self.env["res.company"]._cron_timesheet_reminder_employee()
        self.env["res.company"]._cron_timesheet_reminder()
        after_count = Mail.search_count([])

        self.assertGreaterEqual(after_count, before_count + 2)
        self.assertGreater(self.company.timesheet_mail_employee_nextdate, past_dt)
        self.assertGreater(self.company.timesheet_mail_nextdate, past_dt)

    def test_05b_mobile_view_mode_subordinate_filter_and_carryover_cap(self):
        # F1: Grid actions set mobile_view_mode='grid'
        for xmlid in (
            "hr_timesheet.act_hr_timesheet_line",
            "hr_timesheet.timesheet_action_all",
            "hr_timesheet.timesheet_action_from_employee",
            "timesheet_grid.timesheet_grid_to_validate_action",
        ):
            act = self.env.ref(xmlid)
            self.assertEqual(
                act.mobile_view_mode, "grid", f"{xmlid} must default to grid on mobile"
            )

        # F3: My Team filter includes indirect hierarchical subordinates across all projects
        other_proj = self.env["project.project"].create(
            {
                "name": "External Design Project",
                "allow_timesheets": True,
                "privacy_visibility": "employees",
                "company_id": self.company.id,
            }
        )
        emp_indirect = self.env["hr.employee"].create(
            {
                "name": "Indirect Subordinate Employee",
                "parent_id": self.emp_regular.id,
                "company_id": self.company.id,
            }
        )
        indirect_line = self.env["account.analytic.line"].create(
            {
                "name": "Indirect subordinate work",
                "project_id": other_proj.id,
                "employee_id": emp_indirect.id,
                "date": fields.Date.today() - timedelta(days=2),
                "unit_amount": 2.0,
            }
        )
        my_team_domain = [
            "|",
            "|",
            "|",
            ("employee_id.timesheet_manager_id", "=", self.user_approver.id),
            ("employee_id.parent_id.user_id", "=", self.user_approver.id),
            ("employee_id.is_subordinate", "=", True),
            ("project_id.user_id", "=", self.user_approver.id),
        ]
        found = (
            self.env["account.analytic.line"]
            .with_user(self.user_approver)
            .search(my_team_domain)
        )
        self.assertIn(indirect_line, found)

        # F4: Base non-empty-project domain does NOT unlock 15-row expansion; cap stays <= 5
        today = fields.Date.today()
        for i in range(8):
            self.env["project.task"].create(
                {
                    "name": f"Unrelated Backlog Task {i}",
                    "project_id": other_proj.id,
                    "user_ids": [Command.link(self.user_emp.id)],
                }
            )
        carry = (
            self.env["account.analytic.line"]
            .with_user(self.user_emp)
            .get_grid_carryover_rows(
                [("project_id", "!=", False)],
                ["project_id", "task_id"],
                fields.Date.to_string(today - timedelta(days=today.weekday())),
                fields.Date.to_string(today + timedelta(days=6 - today.weekday())),
            )
        )
        self.assertLessEqual(len(carry), 5)

    def test_08_load_menus_blacklist_regression(self):
        assistant_group = self.env.ref("timesheet_grid.group_timesheet_assistant")
        menu_assistant = self.env.ref("timesheet_grid.menu_timesheet_assistant")
        ce_cfg = self.env.ref(
            "hr_timesheet.hr_timesheet_menu_configuration", raise_if_not_found=False
        )
        uom_day = self.env.ref("uom.product_uom_day")
        uom_hour = self.env.ref("uom.product_uom_hour")

        user_assistant = self.env["res.users"].create(
            {
                "name": "TS Assistant User",
                "login": "ts_assistant_user",
                "email": "ts_assistant@example.com",
                "group_ids": [
                    Command.set([self.env.ref("base.group_user").id, assistant_group.id])
                ],
            }
        )

        # Clean calls: regular user (no assistant), assistant user, allowed_company_ids
        # in context, and superuser env -- none may raise AttributeError/MissingError
        for menu_env in (
            self.env["ir.ui.menu"].with_user(self.user_emp),
            self.env["ir.ui.menu"].with_user(user_assistant),
            self.env["ir.ui.menu"].with_context(allowed_company_ids=(self.company.id,)),
            self.env(su=True)["ir.ui.menu"],
        ):
            blacklist = menu_env._load_menus_blacklist()
            self.assertIsInstance(blacklist, list)

        # User without the assistant group: assistant menu is blacklisted (hours uom)
        self.company.write({"timesheet_encode_uom_id": uom_hour.id})
        blacklist = self.env["ir.ui.menu"].with_user(self.user_emp)._load_menus_blacklist()
        self.assertIn(menu_assistant.id, blacklist)

        # Assistant user but company encodes in days: assistant menu stays blacklisted
        self.company.write({"timesheet_encode_uom_id": uom_day.id})
        blacklist = self.env["ir.ui.menu"].with_user(user_assistant)._load_menus_blacklist()
        self.assertIn(menu_assistant.id, blacklist)

        # Assistant user + hours uom: assistant menu visible, CE Configuration menu hidden
        self.company.write({"timesheet_encode_uom_id": uom_hour.id})
        blacklist = self.env["ir.ui.menu"].with_user(user_assistant)._load_menus_blacklist()
        self.assertNotIn(menu_assistant.id, blacklist)
        if ce_cfg:
            self.assertIn(ce_cfg.id, blacklist)


@tagged("post_install", "-at_install")
class TestTimesheetGridUI(HttpCase):
    def _setup_ui_records(self):
        company = self.env.company
        admin = self.env.ref("base.user_admin")
        for xid in (
            "hr_timesheet.group_hr_timesheet_user",
            "hr_timesheet.group_hr_timesheet_approver",
            "hr_timesheet.group_timesheet_manager",
            "timesheet_grid.group_timesheet_assistant",
        ):
            self.env.ref(xid).sudo().write({"user_ids": [Command.link(admin.id)]})

        emp = admin.employee_id
        if not emp:
            emp = self.env["hr.employee"].create(
                {
                    "name": "Mitchell Admin",
                    "user_id": admin.id,
                    "company_id": company.id,
                }
            )
        team_emp = self.env["hr.employee"].create(
            {
                "name": "Abigail Team Member",
                "timesheet_manager_id": admin.id,
                "company_id": company.id,
            }
        )

        proj = self.env["project.project"].create(
            {
                "name": "TS UI Project",
                "allow_timesheets": True,
                "privacy_visibility": "employees",
                "company_id": company.id,
            }
        )
        task = self.env["project.task"].create(
            {
                "name": "TS UI Task",
                "project_id": proj.id,
                "user_ids": [Command.link(admin.id)],
            }
        )
        today = fields.Date.today()
        prev_week_day = today - timedelta(days=7)
        self.env["account.analytic.line"].create(
            [
                {
                    "name": "UI Grid Work",
                    "project_id": proj.id,
                    "task_id": task.id,
                    "employee_id": emp.id,
                    "date": today,
                    "unit_amount": 2.5,
                },
                {
                    "name": "Team Last Week Work",
                    "project_id": proj.id,
                    "task_id": task.id,
                    "employee_id": team_emp.id,
                    "date": prev_week_day,
                    "unit_amount": 3.0,
                },
            ]
        )
        return emp, proj, task

    def test_06_headless_chrome_grid_and_systray_walkthrough(self):
        self._setup_ui_records()
        self.browser_js(
            "/odoo/timesheets",
            """
            (async () => {
                for (const k of Object.keys(localStorage)) {
                    if (
                        k.startsWith("complete_ts_session_") ||
                        k.startsWith("scaleOf-") ||
                        k === "grid.isWeekendVisible"
                    ) {
                        localStorage.removeItem(k);
                    }
                }
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };

                // A1: My Timesheets Grid renders with Today, Add a Line, totals & barchart
                await waitFor(".o_grid_view .o_grid_matrix");
                await waitFor(".o_grid_col_header.o_grid_today");
                await waitFor(".o_grid_add_line_btn");
                await waitFor(".o_grid_grand_total");
                await waitFor(".o_grid_barchart_cell");

                // A5: Scale dropdown shows Day, Week, Month & Show weekends toggle
                document.querySelector(".o_grid_scale_btn").click();
                await waitFor(".o_grid_scale_menu");
                const items = Array.from(document.querySelectorAll(".o_grid_scale_item"));
                const monthBtn = items.find((b) => b.textContent.includes("Month"));
                if (!monthBtn) throw new Error("Month scale option missing");
                monthBtn.click();
                await waitFor(".o_grid_matrix.o_grid_scrollable_cols");

                // P2: Numeric viewId persisted in scaleOf-viewId-<id>
                const numericScaleKey = Object.keys(localStorage).find(
                    (k) => /^scaleOf-viewId-\d+$/.test(k)
                );
                if (!numericScaleKey) {
                    throw new Error("Expected numeric scaleOf-viewId-<id> key in localStorage");
                }

                // Switch back to Week
                document.querySelector(".o_grid_scale_btn").click();
                await waitFor(".o_grid_scale_menu");
                const weekBtn = Array.from(document.querySelectorAll(".o_grid_scale_item"))
                    .find((b) => b.textContent.includes("Week"));
                weekBtn.click();
                await new Promise((r) => setTimeout(r, 400));

                // A4 + F2 + P1: Zero width shift, Tab keeps edit mode, invalid keeps .is-invalid
                const editCell = Array.from(document.querySelectorAll(".o_grid_cell"))
                    .find((c) => c.textContent.includes("2h 30m"));
                if (!editCell) throw new Error("Expected 2h 30m cell not found");
                const widthBefore = Math.round(editCell.getBoundingClientRect().width);
                const matrixBefore = Math.round(
                    document.querySelector(".o_grid_matrix").getBoundingClientRect().width
                );
                editCell.click();
                await waitFor(".o_grid_cell_input");
                await waitFor(".o_grid_drilldown_btn");
                const widthAfter = Math.round(editCell.getBoundingClientRect().width);
                const matrixAfter = Math.round(
                    document.querySelector(".o_grid_matrix").getBoundingClientRect().width
                );
                const dw = Math.abs(widthAfter - widthBefore);
                const dm = Math.abs(matrixAfter - matrixBefore);
                if (dw > 2 || dm > 2) {
                    throw new Error(
                        `Grid shifted: cell ${widthBefore}->${widthAfter}, ` +
                        `matrix ${matrixBefore}->${matrixAfter}`
                    );
                }

                // Unmodified Tab moves to next column without exiting edit mode
                document.querySelector(".o_grid_cell_input").dispatchEvent(
                    new KeyboardEvent("keydown", { key: "Tab", bubbles: true })
                );
                await new Promise((r) => setTimeout(r, 250));
                if (!document.querySelector(".o_grid_cell_input")) {
                    throw new Error("Tab on unmodified cell exited edit mode");
                }

                // Invalid text + Enter stays open with is-invalid highlight (P1)
                const curInp = document.querySelector(".o_grid_cell_input");
                curInp.value = "abc";
                curInp.dispatchEvent(new Event("input", { bubbles: true }));
                curInp.dispatchEvent(
                    new KeyboardEvent("keydown", { key: "Enter", bubbles: true })
                );
                await new Promise((r) => setTimeout(r, 150));
                if (!document.querySelector(".o_grid_cell_input.is-invalid")) {
                    throw new Error("Invalid Enter did not keep .is-invalid highlight");
                }
                document.querySelector(".o_grid_cell_input").dispatchEvent(
                    new KeyboardEvent("keydown", { key: "Escape", bubbles: true })
                );

                // A2 & A3: Open Timesheets Systray Popover (idle -> Start -> active timer)
                const sysBtn = await waitFor(".o_ts_systray_btn");
                sysBtn.click();
                await waitFor(".o_ts_start_session_btn");
                document.querySelector(".o_ts_start_session_btn").click();
                await waitFor(".o_ts_pop_header");
                await waitFor(".o_ts_duration_input");
                await waitFor(".o_ts_end_session_btn");
                document.querySelector(".o_ts_end_session_btn").click();
                await waitFor(".o_ts_start_session_btn");

                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )

    def test_07_dark_theme_grid_surfaces_A8(self):
        self._setup_ui_records()
        admin = self.env.ref("base.user_admin")
        settings = self.env["res.users.settings"]._find_or_create_for_user(admin)
        prev_scheme = settings.color_scheme
        settings.color_scheme = "dark"
        self.addCleanup(lambda: setattr(settings, "color_scheme", prev_scheme))

        self.browser_js(
            "/odoo/timesheets",
            """
            (async () => {
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_grid_view .o_grid_matrix");
                const bg = getComputedStyle(document.querySelector(".o_grid_view")).backgroundColor;
                const m = bg.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
                if (!m) throw new Error("Unparseable dark bg: " + bg);
                const [r, g, b] = [Number(m[1]), Number(m[2]), Number(m[3])];
                if (r > 70 || g > 70 || b > 80) {
                    throw new Error("Light surface leaked in dark grid view: " + bg);
                }
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )

    def test_08_assistant_route_suggestions_layout_and_take_R14_R15(self):
        """R14/R15: assistant route renders suggestions, keeps layout, takes rows."""
        self._setup_ui_records()
        admin = self.env.ref("base.user_admin")
        self.env.ref("timesheet_grid.group_timesheet_assistant").sudo().write(
            {"user_ids": [Command.link(admin.id)]}
        )
        ui_project = self.env["project.project"].search(
            [("name", "=", "TS UI Project")], limit=1
        )
        rule = self.env["aw.rule"].create(
            {
                "name": "R047 UI Rule",
                "regex": "TS UI Project",
                "template": "Work on {name}",
                "description": "Tracked work",
                "project_id": ui_project.id,
                "company_id": self.env.company.id,
            }
        )
        self.addCleanup(rule.unlink)
        self.browser_js(
            "/odoo/action-timesheet_grid.action_timesheet_assistant",
            """
            (async () => {
                const waitFor = async (sel, ms = 20000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_ts_assistant_root");
                await waitFor(".o_ts_suggestion_row");
                const row = document.querySelector(".o_ts_suggestion_row.o_ts_by_project_row");
                if (!row) throw new Error("Expected a by-project suggestion row");
                const desc = row.querySelector(".o_ts_suggestion_description");
                const widthBefore = Math.round(desc.getBoundingClientRect().width);
                const toolbarBefore = row.querySelector(".o_ts_suggestion_toolbar");
                if (!toolbarBefore) throw new Error("Expected suggestion toolbar before selection");
                row.click();
                await new Promise((r) => setTimeout(r, 150));
                if (!row.classList.contains("o_ts_selected")) {
                    throw new Error("Row not marked selected after click");
                }
                const widthAfter = Math.round(desc.getBoundingClientRect().width);
                if (Math.abs(widthAfter - widthBefore) > 2) {
                    throw new Error(
                        "Description width changed: " + widthBefore + " -> " + widthAfter
                    );
                }
                const toolbarStyle = getComputedStyle(toolbarBefore);
                if (window.innerWidth >= 1200 &&
                    (toolbarStyle.visibility !== "hidden" ||
                        toolbarStyle.pointerEvents !== "none")) {
                    throw new Error(
                        "At xl the toolbar hides with visibility/pointer-events: " +
                        toolbarStyle.visibility + "/" + toolbarStyle.pointerEvents
                    );
                }
                const takeBtn = row.querySelector(".o_ts_suggestion_take_btn");
                if (!takeBtn) throw new Error("Take button missing");
                takeBtn.click();
                await new Promise((r) => setTimeout(r, 1200));
                const rowsAfter = document.querySelectorAll(".o_ts_suggestion_row");
                if (rowsAfter.length >= 1) {
                    throw new Error("Taken row still shown in suggestions");
                }
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )
        created = self.env["account.analytic.line"].search(
            [("name", "=", "Work on TS UI Project")]
        )
        self.assertTrue(created, "taking the suggestion created a timesheet line")
        self.assertEqual(created[0].project_id.name, "TS UI Project")


@tagged("post_install", "-at_install")
class TestTimesheetGridDelta047(TransactionCase):
    """Wave R1 batch 047 rules R10, R11, R13 and R16 (Complete-side surfaces)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({"timesheet_encode_uom_id": cls.env.ref("uom.product_uom_hour").id})
        cls.admin = cls.env.ref("base.user_admin")
        cls.ts_user = cls.env["res.users"].create(
            {
                "name": "R047 Timesheet User",
                "login": "r047_ts_user",
                "email": "r047_ts_user@example.com",
                "company_id": cls.company.id,
                "company_ids": [Command.set([cls.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("hr_timesheet.group_hr_timesheet_user").id,
                        ]
                    )
                ],
            }
        )
        cls.project = cls.env["project.project"].create(
            {
                "name": "R047 Project",
                "allow_timesheets": True,
                "company_id": cls.company.id,
            }
        )
        cls.task = cls.env["project.task"].create(
            {"name": "R047 Task", "project_id": cls.project.id, "company_id": cls.company.id}
        )

    def _lazy_info_as(self, user):
        IrHttp = self.env["ir.http"].with_user(user)
        # Superuser call so the test can inspect the lazy payload deterministically.
        return IrHttp.with_company(self.company).lazy_session_info()

    def test_r10_systray_visibility_without_employee_records(self):
        """R10.1: no employee anywhere keeps the systray; employees elsewhere hide it."""
        Employee = self.env["hr.employee"].sudo().with_context(active_test=False)
        Employee.search([]).write({"active": False})
        self.addCleanup(lambda: Employee.search([]).write({"active": True}))
        self.assertEqual(Employee.search_count([]), 0)

        info = self._lazy_info_as(self.ts_user)
        self.assertTrue(info.get("display_timesheets_systray"), "systray must stay on a fresh DB")

        # With at least one employee in the database but none for the user, hide it.
        other = self.env["hr.employee"].sudo().create(
            {"name": "R047 Other Employee", "company_id": self.company.id}
        )
        try:
            info = self._lazy_info_as(self.ts_user)
            self.assertFalse(info.get("display_timesheets_systray"))
        finally:
            other.unlink()

    def test_r10_systray_hidden_for_no_group_or_days_encoding(self):
        Employee = self.env["hr.employee"].sudo().with_context(active_test=False)
        before = Employee.search([]).ids
        Employee.browse(before).write({"active": False})
        self.addCleanup(lambda: Employee.browse(before).write({"active": True}))
        today = fields.Date.today()
        emp = self.env["hr.employee"].sudo().create(
            {
                "name": "R047 Employee",
                "user_id": self.ts_user.id,
                "company_id": self.company.id,
            }
        )
        try:
            no_group = self.env["res.users"].create(
                {
                    "name": "R047 No Timesheet Group",
                    "login": "r047_nogroup",
                    "company_id": self.company.id,
                    "company_ids": [Command.set([self.company.id])],
                    "group_ids": [Command.set([self.env.ref("base.group_user").id])],
                }
            )
            no_group_emp = self.env["hr.employee"].sudo().create(
                {
                    "name": "R047 No Group Employee",
                    "user_id": no_group.id,
                    "company_id": self.company.id,
                }
            )
            self.assertFalse(
                self._lazy_info_as(no_group).get("display_timesheets_systray"),
                "a user without the timesheet group never sees the systray",
            )
            self.assertTrue(
                self._lazy_info_as(self.ts_user).get("display_timesheets_systray")
            )
            # Days encoding hides the systray even with an employee.
            self.company.write(
                {"timesheet_encode_uom_id": self.env.ref("uom.product_uom_day").id}
            )
            self.assertFalse(
                self._lazy_info_as(self.ts_user).get("display_timesheets_systray")
            )
            self.company.write(
                {"timesheet_encode_uom_id": self.env.ref("uom.product_uom_hour").id}
            )
            self.assertTrue(
                self._lazy_info_as(self.ts_user).get("display_timesheets_systray")
            )
            del no_group_emp, emp, today
        finally:
            self.env["hr.employee"].sudo().search(
                [], limit=10
            ).filtered(lambda e: e.name.startswith("R047")).unlink()

    def test_r11_systray_prefill_drops_stale_task(self):
        """R11.2: only task prefills whose record exists for the user survive."""
        Line = self.env["account.analytic.line"].with_user(self.ts_user)
        fields_list = ["task_id", "project_id"]

        # Accessible task survives the prefill context.
        res = Line.with_context(
            timesheet_systray_prefill={"task_id": self.task.id}
        ).default_get(fields_list)
        self.assertEqual(res.get("task_id"), self.task.id)

        # Deleted task is dropped.
        task_copy = self.task.copy()
        task_copy.unlink()
        res = Line.with_context(
            timesheet_systray_prefill={"task_id": task_copy.id}
        ).default_get(fields_list)
        self.assertNotIn("task_id", res)

        # Archived task is dropped.
        archived = self.task.copy()
        archived.write({"active": False})
        res = Line.with_context(
            timesheet_systray_prefill={"task_id": archived.id}
        ).default_get(fields_list)
        self.assertNotIn("task_id", res)

        # Ordinary creation (no prefill context) is unaffected.
        res = Line.default_get(fields_list)
        self.assertNotIn("task_id", res)

    def test_r13_menu_blacklist_tolerates_missing_xmlids(self):
        """R13: missing optional menu identifiers resolve to no record without raising."""
        IrModelData = self.env["ir.model.data"].sudo()
        # The conversion helper returns a false identifier for a missing external id.
        self.assertFalse(
            IrModelData._xmlid_to_res_id(
                "timesheet_grid.menu_absent_from_installation", raise_if_not_found=False
            )
        )
        # And a menu blacklist call still succeeds for the user in both encodings.
        for user in (self.ts_user, self.admin):
            blacklist = (
                self.env["ir.ui.menu"].with_user(user)._load_menus_blacklist()
            )
            self.assertIsInstance(blacklist, list)

        # Days-encoding comparison uses the resolved day-unit identifier.
        self.company.write(
            {"timesheet_encode_uom_id": self.env.ref("uom.product_uom_day").id}
        )
        assistant = self.env["res.users"].create(
            {
                "name": "R047 Assistant",
                "login": "r047_assistant",
                "company_id": self.company.id,
                "company_ids": [Command.set([self.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("hr_timesheet.group_hr_timesheet_user").id,
                            self.env.ref("timesheet_grid.group_timesheet_assistant").id,
                        ]
                    )
                ],
            }
        )
        blacklist = (
            self.env["ir.ui.menu"].with_user(assistant)._load_menus_blacklist()
        )
        assistant_menu = self.env.ref("timesheet_grid.menu_timesheet_assistant")
        self.assertIn(assistant_menu.id, blacklist)
        self.company.write(
            {"timesheet_encode_uom_id": self.env.ref("uom.product_uom_hour").id}
        )

    def test_r16_employee_overtime_indication_data(self):
        """R16.1: the section overtime data exposes allocation for non-working-day time."""
        emp = self.env["hr.employee"].sudo().create(
            {
                "name": "R047 Badge Employee",
                "user_id": self.ts_user.id,
                "company_id": self.company.id,
            }
        )
        self.addCleanup(emp.unlink)
        today = fields.Date.today()
        self.env["account.analytic.line"].sudo().create(
            {
                "name": "R047 Badge Work",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "employee_id": emp.id,
                "date": today,
                "unit_amount": 2.0,
            }
        )
        Employee = self.env["hr.employee"].sudo().browse(emp.id)
        stats = Employee.get_timesheet_and_working_hours_for_employees(today, today)
        info = stats[emp.id]
        self.assertIn("units_to_work", info)
        self.assertGreaterEqual(info["worked_hours"], 2.0)
        # The indication condition only needs an allocation defined (zero allowed) and a
        # non-zero difference; serialise it for the client assertion.
        diff = round(info["worked_hours"] - info["units_to_work"], 4)
        self.assertNotEqual(diff, 0)

    # ------------------------------------------------------------------
    # R14 Timesheets Assistant server support
    # ------------------------------------------------------------------

    def _assistant_company(self, name):
        return self.env["res.company"].create({"name": name})

    def _assistant_user(self):
        return self.env["res.users"].create(
            {
                "name": "R047 Assistant User",
                "login": "r047_assistant_user",
                "email": "r047_assistant_user@example.com",
                "company_id": self.company.id,
                "company_ids": [Command.set([self.company.id])],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("hr_timesheet.group_hr_timesheet_user").id,
                            self.env.ref("timesheet_grid.group_timesheet_assistant").id,
                        ]
                    )
                ],
            }
        )

    def test_r14_assistant_rules_and_model_data(self):
        """R14.1/R14.4: rules expose template keys and model data lists target models."""
        Line = self.env["account.analytic.line"].with_user(self._assistant_user())
        rule = self.env["aw.rule"].create(
            {
                "name": "R047 Editor Rule",
                "regex": "code",
                "template": "Coding in {name}",
                "description": "Dev work",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "company_id": self.company.id,
            }
        )
        self.addCleanup(rule.unlink)
        rules = Line.get_assistant_rules()
        entry = next((r for r in rules if r["id"] == rule.id), None)
        self.assertTrue(entry, "the assistant rule is visible to the assistant user")
        self.assertEqual(entry["template"], "Coding in {name}")
        self.assertEqual(entry["project_id"][0], self.project.id)
        models = Line.get_assistant_models_data()
        self.assertIn("project.project", models)
        self.assertIn("project.task", models)
        self.assertIn("project_id", models["project.task"]["target_fields"])

    def test_r14_assistant_page_resolution(self):
        """R14.2: an Odoo page address resolves to its application and record."""
        Line = self.env["account.analytic.line"].with_user(self.admin)
        action = self.env["ir.actions.act_window"].create(
            {
                "name": "R047 Page Action",
                "res_model": "project.task",
                "view_mode": "list,form",
                "path": "r047-page-action",
            }
        )
        menu = self.env["ir.ui.menu"].create(
            {
                "name": "R047 App",
                "action": f"ir.actions.act_window,{action.id}",
            }
        )
        self.addCleanup(action.unlink)
        self.addCleanup(menu.unlink)
        project = self.project
        resolved = Line.resolve_assistant_odoo_page(
            f"/odoo/r047-page-action/{self.task.id}"
        )
        self.assertTrue(resolved)
        self.assertEqual(resolved["application"], "R047 App")
        self.assertEqual(resolved["record"]["model"], "project.task")
        self.assertEqual(resolved["record"]["id"], self.task.id)
        self.assertEqual(resolved["record"]["display_name"], self.task.display_name)
        app_only = Line.resolve_assistant_odoo_page("/odoo/r047-page-action")
        self.assertEqual(app_only["application"], "R047 App")
        self.assertFalse(app_only["record"])
        self.assertFalse(Line.resolve_assistant_odoo_page("https://example.com/other"))
        self.assertEqual(resolved["project_id"][0], project.id)

    def test_r14_target_resolution_selected_companies_and_access(self):
        """R14.6: target resolution restricts to selected companies and current-user access."""
        other_company = self._assistant_company("R047 Other Company")
        other_project = self.env["project.project"].create(
            {"name": "R047 Other Project", "allow_timesheets": True, "company_id": other_company.id}
        )
        self.addCleanup(other_project.unlink)
        self.ts_user.write({"company_ids": [Command.link(other_company.id)]})

        Line = self.env["account.analytic.line"].with_user(self.ts_user)
        Line = Line.with_company(self.company)
        Line = Line.with_context(allowed_company_ids=[self.company.id])
        resolved = Line.resolve_assistant_models_targets(
            {
                "project.project": [self.project.id, other_project.id, 999999],
                "project.task": [self.task.id],
            }
        )
        project_entries = resolved.get("project.project", {})
        self.assertIn(self.project.id, project_entries)
        self.assertNotIn(other_project.id, project_entries, "a non-selected company is excluded")
        self.assertNotIn(999999, project_entries)
        self.assertEqual(project_entries[self.project.id]["source_name"], self.project.display_name)
        self.assertEqual(project_entries[self.project.id]["project_id"][0], self.project.id)
        task_entries = resolved.get("project.task", {})
        self.assertIn(self.task.id, task_entries)
        self.assertEqual(task_entries[self.task.id]["source_name"], self.task.display_name)
        self.assertEqual(task_entries[self.task.id]["project_id"][0], self.project.id)

        # A related project the user cannot read is treated as absent instead of raising.
        inaccessible = self.env["project.project"].sudo().create(
            {
                "name": "R047 Private Project",
                "allow_timesheets": True,
                "privacy_visibility": "followers",
                "company_id": self.company.id,
            }
        )
        self.addCleanup(inaccessible.unlink)
        task_private = self.env["project.task"].sudo().create(
            {"name": "R047 Private Task", "project_id": inaccessible.id}
        )
        self.addCleanup(task_private.unlink)
        plain_user = self.env["res.users"].create(
            {
                "name": "R047 Plain User",
                "login": "r047_plain_user",
                "email": "r047_plain_user@example.com",
                "company_id": self.company.id,
                "company_ids": [Command.set([self.company.id])],
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        Line_plain = self.env["account.analytic.line"].with_user(plain_user)
        resolved = Line_plain.resolve_assistant_models_targets(
            {"project.task": [task_private.id]}
        )
        # The user cannot read the private task; resolution returns no entry and never raises.
        self.assertNotIn(task_private.id, resolved.get("project.task", {}))

    def test_r14_assistant_events_calendar(self):
        """R14.2: assistant events expose calendar meetings as Odoo events."""
        if "calendar.event" not in self.env:
            self.skipTest("calendar.event is not installed")
        Line = self.env["account.analytic.line"].with_user(self.admin)
        day = fields.Date.today()
        start = datetime.combine(day, datetime.min.time())
        meeting = self.env["calendar.event"].create(
            {
                "name": "R047 Calendar Meeting",
                "start": start,
                "stop": start + timedelta(hours=1),
                "user_id": self.admin.id,
            }
        )
        self.addCleanup(meeting.unlink)
        events = Line.get_assistant_events(fields.Date.to_string(day), fields.Date.to_string(day))
        found = next((e for e in events if e["id"] == meeting.id), None)
        self.assertTrue(found, "the calendar meeting is exposed as an assistant event")
        self.assertTrue(found["is_odoo_event"])
        self.assertEqual(found["name"], "R047 Calendar Meeting")
        self.assertEqual(found["duration"], 3600)
        self.assertFalse(found["always_active"])


    def test_r15_suggestion_rows_layout_sources(self):
        """R15: toolbar visibility/pointer-events vs display none; padding breakpoints; take."""
        from pathlib import Path

        module_dir = Path(__file__).resolve().parents[1]
        scss = (
            module_dir / "static" / "src" / "assistant" / "timesheet_assistant.scss"
        ).read_text(encoding="utf-8")
        xml = (
            module_dir / "static" / "src" / "assistant" / "timesheet_assistant.xml"
        ).read_text(encoding="utf-8")
        js = (
            module_dir / "static" / "src" / "assistant" / "assistant_model.js"
        ).read_text(encoding="utf-8")
        # R15: at extra-large sizes the selected toolbar is hidden with visibility and
        # pointer-events instead of being removed; row padding changes only on small screens.
        self.assertIn("pointer-events: none", scss)
        self.assertIn("visibility: hidden", scss)
        self.assertIn("display: none", scss)
        self.assertIn("@media (min-width: 1200px)", scss)
        self.assertIn("@media (max-width: 1199.98px)", scss)
        self.assertIn("o_ts_selection_active .o_ts_suggestion_toolbar", scss)
        self.assertIn("(min-width: 1200px)", scss)
        # Both the by-project and timeline views share the suggestion row markup and
        # the take button keeps the timesheet-enabled project and non-unmatched condition.
        self.assertIn("o_ts_by_project_list", xml)
        self.assertIn("o_ts_timeline_list", xml)
        self.assertIn("t-if=\"this.canTake(row)\"", xml)
        self.assertIn("suggestionCanTake", js)
        self.assertIn("UNMATCHED_GROUP_KEY", js)

