# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import fields
from odoo.tests import HttpCase, TransactionCase, tagged


def make_calendar(env, name, workdays=(0, 1, 2, 3, 4)):
    """A weekly calendar with the given working weekdays (0 = Monday)."""
    return env["resource.calendar"].create(
        {
            "name": name,
            "company_id": env.company.id,
            "attendance_ids": [
                (0, 0, {"dayofweek": str(day), "hour_from": 8.0, "hour_to": 16.0})
                for day in workdays
            ],
        }
    )


def make_employee(env, name, calendar, **values):
    """An employee with a contract version on the given calendar."""
    vals = {
        "name": name,
        "company_id": env.company.id,
        "resource_calendar_id": calendar.id,
        "contract_date_start": date(2026, 1, 1),
        "date_version": date(2026, 1, 1),
    }
    vals.update(values)
    return env["hr.employee"].create(vals)


@tagged("post_install", "-at_install")
class TestTimesheetUnavailability047(TransactionCase):
    """R16.3: unavailability cells are the two whole-day weekend columns plus the employee's own
    day off, for an employee grouping and for the current user's My Timesheets grouping."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.five_day = make_calendar(cls.env, "R047 5-day week")
        # Wednesday off: the employee's own day off, in addition to the weekend.
        cls.four_day = make_calendar(cls.env, "R047 4-day week", (0, 1, 3, 4))
        cls.emp_five = make_employee(cls.env, "R047 Five Day Employee", cls.five_day)
        cls.emp = make_employee(cls.env, "R047 Four Day Employee", cls.four_day)
        cls.user = cls.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "R047 Unavailability User",
                "login": "r047_unavailability_user",
                "company_id": cls.env.company.id,
                "company_ids": [(6, 0, [cls.env.company.id])],
                "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )
        cls.emp.user_id = cls.user

    def test_r16_unavailability_two_whole_days_and_own_day_off(self):
        Line = self.env["account.analytic.line"]
        week = ("2026-11-16", "2026-11-22")  # Monday to Sunday

        # The 5-day employee: the two whole-day weekend columns only.
        result = Line.grid_unavailability(*week, "employee_id", [self.emp_five.id])
        self.assertEqual(result, {self.emp_five.id: ["2026-11-21", "2026-11-22"]})

        # The 4-day employee: the two weekend columns plus the employee's own Wednesday off.
        result = Line.grid_unavailability(*week, "employee_id", [self.emp.id])
        self.assertEqual(
            result, {self.emp.id: ["2026-11-18", "2026-11-21", "2026-11-22"]}
        )

        # The same dates for the current user's grouping (My Timesheets).
        current = (
            Line.with_user(self.user)
            .with_context(get_current_user_unavailable_dates=True)
            .grid_unavailability(*week)
        )
        self.assertEqual(
            current, {False: ["2026-11-18", "2026-11-21", "2026-11-22"]}
        )

        # A grouping that is neither an employee nor the current user falls back to the company
        # calendar: the two weekend columns only.
        company = Line.grid_unavailability(*week)
        self.assertEqual(company, {False: ["2026-11-21", "2026-11-22"]})


@tagged("post_install", "-at_install")
class TestTimesheetUnavailabilityUI047(HttpCase):
    """R16.3 in the browser: the cell counts in the employee section header and in the row cells."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.user = cls.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": "R047 Unavailability Manager",
                "login": "r047_unavailability_manager",
                "password": "r047_unavailability_manager",
                "company_id": cls.company.id,
                "company_ids": [(6, 0, [cls.company.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("hr_timesheet.group_hr_timesheet_user").id,
                            cls.env.ref("hr_timesheet.group_hr_timesheet_approver").id,
                            cls.env.ref("hr_timesheet.group_timesheet_manager").id,
                        ],
                    )
                ],
            }
        )
        # Wednesday off, plus the two weekend columns: the expected three unavailable cells.
        cls.calendar = make_calendar(cls.env, "R047 UI 4-day week", (0, 1, 3, 4))
        cls.emp = make_employee(
            cls.env,
            "R047 Unavailability Employee",
            cls.calendar,
            user_id=cls.user.id,
        )
        cls.project = cls.env["project.project"].create(
            {
                "name": "R047 Unavailability Project",
                "allow_timesheets": True,
                "privacy_visibility": "employees",
                "company_id": cls.company.id,
            }
        )
        cls.env["account.analytic.line"].sudo().create(
            {
                "name": "R047 Unavailability Work",
                "project_id": cls.project.id,
                "employee_id": cls.emp.id,
                "date": fields.Date.today(),
                "unit_amount": 2.0,
            }
        )

    def _check_grid_counts(self, path, header_count):
        """The counts follow the drawn week and the calendar of each surface: the grid never marks
        today's column unavailable (baseline `!col.isToday`), so the expected counts are derived
        from the rendered column headers instead of being hard-coded (works on any weekday).
        Column headers use the company/current-user calendar (weekend columns only on All
        Timesheets, weekend plus the current user's Wednesday off on My Timesheets); the
        employee's section fillers and row cells use the employee's own calendar (weekend plus
        Wednesday off), still excluding today's column."""
        script = ("""
            (async () => {
                for (const k of Object.keys(localStorage)) {
                    if (k.startsWith("scaleOf-") || k === "grid.isWeekendVisible") {
                        localStorage.removeItem(k);
                    }
                }
                const waitFor = async (fn, message, ms = 20000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const value = fn();
                        if (value) return value;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for: " + message);
                };
                await waitFor(() => document.querySelector(".o_grid_matrix"), "the grid");
                await waitFor(
                    () => document.querySelectorAll(".o_grid_cell").length >= 7,
                    "the row cells"
                );
                const columns = Array.from(document.querySelectorAll(".o_grid_col_header")).map(
                    (el) => ({
                        weekday: (el.querySelector(".o_grid_col_line1")?.textContent || "")
                            .replace(",", "")
                            .trim(),
                        isToday: el.classList.contains("o_grid_today"),
                    })
                );
                const isWeekend = (weekday) => weekday === "Sat" || weekday === "Sun";
                const isOwnDayOff = (weekday) => isWeekend(weekday) || weekday === "Wed";
                const myMode = HEADER_COUNT === 3;
                const expectedHeaders = columns.filter(
                    (col) =>
                        !col.isToday &&
                        (myMode ? isOwnDayOff(col.weekday) : isWeekend(col.weekday))
                ).length;
                const expectedRow = columns.filter(
                    (col) => !col.isToday && isOwnDayOff(col.weekday)
                ).length;
                const colCount = columns.length;
                const cells = document.querySelectorAll(".o_grid_cell");
                const unavailable = document.querySelectorAll(".o_grid_cell.o_grid_unavail");
                const headers = document.querySelectorAll(".o_grid_col_header.o_grid_unavail");
                if (headers.length !== expectedHeaders) {
                    throw new Error(
                        "Expected " + expectedHeaders + " unavailable column headers, got " +
                        headers.length + " (columns " + JSON.stringify(columns) + ")"
                    );
                }
                if (cells.length !== colCount) {
                    throw new Error(
                        "Expected " + colCount + " row cells, got " + cells.length
                    );
                }
                if (unavailable.length !== expectedRow) {
                    throw new Error(
                        "Expected " + expectedRow + " unavailable row cells, got " +
                        unavailable.length
                    );
                }
                const sections = document.querySelectorAll(".o_grid_section_header");
                if (sections.length) {
                    await waitFor(
                        () =>
                            document.querySelectorAll(".o_grid_section_cell").length >=
                            colCount,
                        "the employee section header cells"
                    );
                    const sectionCells = document.querySelectorAll(".o_grid_section_cell");
                    if (sectionCells.length !== colCount) {
                        throw new Error(
                            "Expected " + colCount + " section cells, got " + sectionCells.length
                        );
                    }
                    // The section's own add-line filler cells follow the employee calendar.
                    const fillers = document.querySelectorAll(
                        ".o_grid_add_line_filler:not(.o_grid_sticky_right)"
                    );
                    const fillerUnavailable = document.querySelectorAll(
                        ".o_grid_add_line_filler.o_grid_unavail"
                    );
                    if (fillers.length !== colCount || fillerUnavailable.length !== expectedRow) {
                        throw new Error(
                            "Expected " + colCount + " section fillers with " + expectedRow +
                            " unavailable, got " + fillers.length + "/" + fillerUnavailable.length
                        );
                    }
                }
                console.log("test successful");
            })().catch((error) => { console.error(error); });
            """).replace("HEADER_COUNT", str(header_count))
        self.browser_js(
            path,
            script,
            login="r047_unavailability_manager",
            timeout=90,
        )

    def test_r16_unavailability_section_and_row_counts(self):
        # All Timesheets: the employee section header cells and the project row cells.
        self._check_grid_counts("/odoo/action-hr_timesheet.timesheet_action_all", 2)

    def test_r16_unavailability_my_timesheets_row_counts(self):
        # My Timesheets: the current user's own day off and the weekend in the row cells.
        self._check_grid_counts("/odoo/timesheets", 3)
