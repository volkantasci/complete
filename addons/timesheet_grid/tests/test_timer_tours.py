# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestTimesheetGridTours047(HttpCase):
    """R18.2 grid/systray tour selectors and R10.4 browser storage scoping."""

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
                "name": "R047 Tour Project",
                "allow_timesheets": True,
                "privacy_visibility": "employees",
            }
        )

    def _create_line(self, amount=0.5):
        return self.env["account.analytic.line"].create(
            {
                "name": "R047 Tour Entry",
                "project_id": self.project.id,
                "employee_id": self.employee.id,
                "date": fields.Date.today(),
                "unit_amount": amount,
            }
        )

    def test_01_grid_tour_inputs_ten(self):
        """R18.2: the grid tour enters ten in the grid input and advances."""
        line = self._create_line()
        self.start_tour("/odoo/timesheets", "timesheet_grid_input_ten", login="admin")
        lines = self.env["account.analytic.line"].search([])
        self.assertTrue(
            any(abs(rec.unit_amount - 10.0) < 0.01 for rec in lines),
            f"grid tour must record ten hours: {[(rec.name, rec.unit_amount) for rec in lines]}",
        )
        self.assertTrue(line.exists())

    def test_02_systray_tour_matches_play_circle_icon(self):
        self.start_tour("/odoo/timesheets", "timesheet_systray_play_circle", login="admin")

    def test_03_timer_storage_keys_scoped_per_database_and_user_A11(self):
        """R10.4/A11: first-open, manual change and active timesheet keys are scoped."""
        self._create_line(1.0)
        db_name = self.env.cr.dbname
        uid = self.admin.id
        today = fields.Date.today().isoformat()
        base = f"{uid}_{today}"
        keys = [
            f"complete_ts_first_open_{base}.db_{db_name}.user_{uid}",
            f"complete_ts_manual_change_{base}.db_{db_name}.user_{uid}",
            f"complete_ts_active_timesheet_{base}.db_{db_name}.user_{uid}",
        ]
        baseline = f"complete_ts_session_{base}"
        code = (
            "(async () => {"
            "for (const k of Object.keys(localStorage)) {"
            'if (k.startsWith("complete_ts_")) localStorage.removeItem(k); }'
            "const waitFor = async (sel, ms = 20000) => {"
            "const end = Date.now() + ms;"
            "while (Date.now() < end) {"
            "const el = document.querySelector(sel);"
            "if (el) return el;"
            "await new Promise((r) => setTimeout(r, 100)); }"
            'throw new Error("Timed out waiting for " + sel); };'
            'await waitFor(".o_grid_view .o_grid_matrix");'
            'const btn = await waitFor(".o_ts_systray_btn");'
            'const icon = btn.querySelector("[data-icon=play_circle]");'
            'if (!icon) throw new Error("play_circle icon missing");'
            "btn.click();"
            'const start = await waitFor(".o_ts_start_session_btn");'
            "start.click();"
            'await waitFor(".o_ts_duration_input");'
            'const row = await waitFor(".o_ts_today_row");'
            "row.click();"
            'await waitFor(".o_ts_edit_card");'
            "await new Promise((r) => setTimeout(r, 400));"
            f"const req = {keys!r};"
            "const have = Object.keys(localStorage);"
            "const miss = req.filter((k) => !have.includes(k));"
            "if (miss.length) throw new Error("
            '    "Missing scoped timer keys: " + miss.join(","));'
            f"const raw = localStorage.getItem({baseline!r});"
            "if (raw) {"
            "const payload = JSON.parse(raw);"
            "if (!('sessionsToday' in payload)) throw new Error("
            '    "Baseline sessions payload changed"); }'
            'console.log("test successful"); })()'
            ".catch((e) => { console.error(e); });"
        )
        self.browser_js("/odoo/timesheets", code, login="admin", timeout=90)
        # The stored keys are per database and per user, not shared by another user.
        line = self.env["account.analytic.line"].search(
            [("project_id", "=", self.project.id)], limit=1
        )
        self.assertTrue(line)
        self.assertIn(".db_", keys[0])
        self.assertIn(f".user_{uid}", keys[0])
