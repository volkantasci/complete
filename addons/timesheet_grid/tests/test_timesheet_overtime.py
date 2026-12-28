# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestTimesheetOvertime047(HttpCase):
    """R16.2: project and task rows show allocated-minus-recorded hours, with the colour
    thresholds by spent over allocated, and only when the allocation is above zero."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        for xid in (
            "hr_timesheet.group_hr_timesheet_user",
            "hr_timesheet.group_hr_timesheet_approver",
            "hr_timesheet.group_timesheet_manager",
            "timesheet_grid.group_timesheet_assistant",
        ):
            cls.env.ref(xid).sudo().write({"user_ids": [cls.admin.id]})
        cls.employee = cls.admin.employee_id or cls.env["hr.employee"].create(
            {"name": "Mitchell Admin", "user_id": cls.admin.id}
        )
        cls.project = cls.env["project.project"].create(
            {
                "name": "R047 Overtime Project",
                "allow_timesheets": True,
                "privacy_visibility": "employees",
                "allocated_hours": 30.0,
            }
        )
        # 30 h allocated across three tasks; 22 h recorded: the project is 8 h under.
        cls.task_warning = cls.env["project.task"].create(
            {"name": "R047 Overtime Warning Task", "project_id": cls.project.id}
        )
        cls.task_success = cls.env["project.task"].create(
            {"name": "R047 Overtime Success Task", "project_id": cls.project.id}
        )
        cls.task_danger = cls.env["project.task"].create(
            {"name": "R047 Overtime Danger Task", "project_id": cls.project.id}
        )
        cls.task_warning.write({"allocated_hours": 10.0})
        cls.task_success.write({"allocated_hours": 10.0})
        cls.task_danger.write({"allocated_hours": 10.0})
        today = fields.Date.today()
        cls.env["account.analytic.line"].sudo().create(
            [
                {
                    "name": "R047 Overtime Work Warning",
                    "project_id": cls.project.id,
                    "task_id": cls.task_warning.id,
                    "employee_id": cls.employee.id,
                    "user_id": cls.admin.id,
                    "date": today,
                    "unit_amount": 9.0,
                },
                {
                    "name": "R047 Overtime Work Success",
                    "project_id": cls.project.id,
                    "task_id": cls.task_success.id,
                    "employee_id": cls.employee.id,
                    "user_id": cls.admin.id,
                    "date": today,
                    "unit_amount": 2.0,
                },
                {
                    "name": "R047 Overtime Work Danger",
                    "project_id": cls.project.id,
                    "task_id": cls.task_danger.id,
                    "employee_id": cls.employee.id,
                    "user_id": cls.admin.id,
                    "date": today,
                    "unit_amount": 11.0,
                },
            ]
        )
        cls.env.flush_all()

    def test_r16_project_and_task_overtime_data(self):
        project_data = self.project.get_planned_and_worked_hours()[self.project.id]
        task_data = self.task_danger.get_planned_and_worked_hours()[self.task_danger.id]
        self.assertAlmostEqual(project_data["allocated_hours"], 30.0)
        self.assertAlmostEqual(project_data["worked_hours"], 22.0)
        self.assertAlmostEqual(task_data["allocated_hours"], 10.0)
        self.assertAlmostEqual(task_data["worked_hours"], 11.0)

    def test_r16_row_overtime_badges(self):
        self.browser_js(
            "/odoo/timesheets",
            """
            (async () => {
                const waitFor = async (fn, message, ms = 25000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const value = fn();
                        if (value) {
                            return value;
                        }
                        await new Promise((resolve) => setTimeout(resolve, 100));
                    }
                    throw new Error("Timed out waiting for: " + message);
                };
                await waitFor(
                    () => [...document.querySelectorAll(".o_grid_row_part")].some(
                        (el) => el.textContent.includes("R047 Overtime Project")
                    ),
                    "the project row"
                );
                await new Promise((resolve) => setTimeout(resolve, 2000));
                const rows = [...document.querySelectorAll(".o_grid_row_header")].map((row) => ({
                    label: [...row.querySelectorAll(".o_grid_row_part")]
                        .map((el) => el.textContent.trim())
                        .join(" | "),
                    badges: [...row.querySelectorAll(".o_grid_overtime_badge")].map((el) => ({
                        text: el.textContent.trim(),
                        cls: el.className,
                        title: el.title,
                    })),
                }));
                const rowOf = (text) => rows.find((row) => row.label.includes(text));
                const expectBadge = (text, expectedText, expectedTone) => {
                    const row = rowOf(text);
                    if (!row) {
                        throw new Error("Missing row " + text + ": " + JSON.stringify(rows));
                    }
                    const badge = row.badges.find(
                        (item) => item.text === expectedText && item.cls.includes(expectedTone)
                    );
                    if (!badge) {
                        throw new Error(
                            "Missing badge on " + text + ": " + JSON.stringify(row) +
                            ", expected " + expectedText + " " + expectedTone
                        );
                    }
                    if (!badge.title.includes("Difference between allocated and recorded time")) {
                        throw new Error("Unexpected tooltip on " + text + ": " + badge.title);
                    }
                };
                expectBadge("R047 Overtime Project", "+8h", "text-success");
                expectBadge("R047 Overtime Warning Task", "+1h", "text-warning");
                expectBadge("R047 Overtime Success Task", "+8h", "text-success");
                expectBadge("R047 Overtime Danger Task", "-1h", "text-danger");
                console.log("test successful");
            })().catch((error) => { console.error(error); });
            """,
            login="admin",
            timeout=120,
        )
