# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestTimesheetGrid(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.project = cls.env["project.project"].create({
            "name": "Complete ERP Delivery",
            "allow_timesheets": True,
        })
        cls.task = cls.env["project.task"].create({
            "name": "Grid Engine Integration",
            "project_id": cls.project.id,
        })
        cls.employee_user = new_test_user(
            cls.env,
            login="ts_grid_employee",
            groups="base.group_user,hr_timesheet.group_hr_timesheet_user",
        )
        cls.manager_user = new_test_user(
            cls.env,
            login="ts_grid_manager",
            groups="base.group_user,hr_timesheet.group_timesheet_manager",
        )
        cls.employee = cls.env["hr.employee"].create(
            dict(name="Timesheet Engineer", user_id=cls.employee_user.id, company_id=cls.company.id)
        )

    def _log_hours(self, label, entry_date, hours, user=None):
        model = self.env["account.analytic.line"]
        if user:
            model = model.with_user(user)
        return model.create(
            dict(
                name=label,
                date=entry_date,
                unit_amount=hours,
                project_id=self.project.id,
                task_id=self.task.id,
                employee_id=self.employee.id,
            )
        )

    def test_module_replaces_enterprise_stub(self):
        mod = self.env["ir.module.module"].search([("name", "=", "timesheet_grid")], limit=1)
        self.assertTrue(mod)
        self.assertEqual(mod.state, "installed")
        self.assertFalse(mod.to_buy)
        self.assertEqual(mod.license, "AGPL-3")
        self.assertTrue(mod.application)

    def test_grid_view_read_and_inline_adjust(self):
        act_my = self.env.ref("hr_timesheet.act_hr_timesheet_line")
        self.assertTrue(act_my.view_mode.startswith("grid"))
        entry = self._log_hours("Initial grid work", date(2026, 6, 1), 2.5)
        data = self.env["account.analytic.line"].complete_grid_read(
            domain=[("project_id", "=", self.project.id)],
            row_fields=["project_id", "task_id"],
            col_field="date",
            measure_field="unit_amount",
            span="week",
            anchor="2026-06-03",
        )
        self.assertEqual(len(data["rows"]), 1)
        self.assertAlmostEqual(data["rows"][0]["values"][0], 2.5)
        self.assertAlmostEqual(data["grand_total"], 2.5)

        self.env["account.analytic.line"].complete_grid_adjust(
            domain=[("project_id", "=", self.project.id)],
            row_domain=data["rows"][0]["domain"],
            col_field="date",
            col_start="2026-06-01",
            col_end="2026-06-02",
            measure_field="unit_amount",
            new_value=4.0,
            old_value=2.5,
        )
        self.assertAlmostEqual(entry.unit_amount, 4.0)

    def test_timer_rounding_rules(self):
        self.company.write({
            "timesheet_timer_min_minutes": 15,
            "timesheet_timer_rounding_minutes": 15,
        })
        Line = self.env["account.analytic.line"]
        self.assertAlmostEqual(Line._apply_timer_rounding(4.0, self.company), 15.0)
        self.assertAlmostEqual(Line._apply_timer_rounding(17.0, self.company), 30.0)
        self.assertAlmostEqual(Line._apply_timer_rounding(30.0, self.company), 30.0)
        self.assertAlmostEqual(Line._apply_timer_rounding(0.0, self.company), 0.0)

        # Settings wizard round-trip persists timer policy on company
        cfg = self.env["res.config.settings"].create({
            "timesheet_timer_min_minutes": 10,
            "timesheet_timer_rounding_minutes": 5,
        })
        cfg.set_values()
        self.assertEqual(self.company.timesheet_timer_min_minutes, 10)
        self.assertEqual(self.company.timesheet_timer_rounding_minutes, 5)

    def test_live_timer_and_validation_lock(self):
        self.company.write({
            "timesheet_timer_min_minutes": 0,
            "timesheet_timer_rounding_minutes": 0,
        })
        entry = self._log_hours("Timer session", date(2026, 6, 2), 1.0, user=self.employee_user)
        entry.action_timer_start()
        self.assertTrue(entry.is_timer_running)
        entry.user_timer_id.sudo().write({
            "timer_start": fields.Datetime.now() - timedelta(minutes=30),
        })
        elapsed = entry.action_timer_stop()
        self.assertFalse(entry.is_timer_running)
        self.assertGreaterEqual(elapsed, 29.0)
        self.assertAlmostEqual(entry.unit_amount, 1.5, places=1)

        with self.assertRaises(AccessError):
            entry.with_user(self.employee_user).action_validate_timesheet()

        entry.with_user(self.manager_user).action_validate_timesheet()
        self.assertTrue(entry.validated)
        self.assertEqual(entry.validated_by_id, self.manager_user)

        with self.assertRaises(UserError):
            entry.with_user(self.employee_user).write({"unit_amount": 9.0})
        with self.assertRaises(UserError):
            entry.with_user(self.employee_user).unlink()

        entry.with_user(self.manager_user).action_invalidate_timesheet()
        self.assertFalse(entry.validated)
        entry.with_user(self.employee_user).write({"unit_amount": 2.0})
        self.assertAlmostEqual(entry.unit_amount, 2.0)

    def test_batch_validation_wizard(self):
        early = self._log_hours("Early week work", date(2026, 6, 1), 3.0)
        later = self._log_hours("Next week work", date(2026, 6, 10), 4.0)
        wiz = self.env["complete.timesheet.validate.wizard"].with_user(self.manager_user).create({
            "date_upto": date(2026, 6, 7),
            "employee_ids": [self.employee.id],
            "project_ids": [self.project.id],
        })
        notif = wiz.action_validate_batch()
        self.assertEqual(notif["tag"], "display_notification")
        self.assertTrue(early.validated)
        self.assertFalse(later.validated)
        with self.assertRaises(UserError):
            wiz.action_validate_batch()
