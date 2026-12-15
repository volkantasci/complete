# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleTimesheetEnterprise(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.hour_uom = cls.env.ref("uom.product_uom_hour")
        cls.partner = cls.env["res.partner"].create({"name": "STE Customer"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "STE Billable Service",
                "type": "service",
                "invoice_policy": "delivery",
                "service_type": "timesheet",
                "service_tracking": "no",
                "uom_id": cls.hour_uom.id,
                "list_price": 100.0,
            }
        )
        cls.project = cls.env["project.project"].create(
            {
                "name": "STE Project",
                "allow_timesheets": True,
                "allow_billable": True,
                "partner_id": cls.partner.id,
                "privacy_visibility": "employees",
                "company_id": cls.company.id,
            }
        )
        cls.task = cls.env["project.task"].create(
            {
                "name": "STE Task",
                "project_id": cls.project.id,
                "allocated_hours": 20.0,
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "STE Employee",
                "work_email": "ste@example.com",
                "company_id": cls.company.id,
                "billable_time_target": 40.0,
            }
        )
        cls.other_employee = cls.env["hr.employee"].create(
            {
                "name": "STE Colleague",
                "work_email": "ste2@example.com",
                "company_id": cls.company.id,
                "billable_time_target": 40.0,
            }
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 20.0,
                            "price_unit": 100.0,
                        }
                    )
                ],
            }
        )
        cls.order.action_confirm()
        cls.sale_line = cls.order.order_line[:1]
        cls.task.write({"sale_line_id": cls.sale_line.id})
        today = fields.Date.today()
        cls.today = today
        cls.validated_line = cls.env["account.analytic.line"].create(
            {
                "name": "Validated work",
                "project_id": cls.project.id,
                "task_id": cls.task.id,
                "employee_id": cls.employee.id,  # validated entry
                "unit_amount": 3.0,
                "date": today,
                "so_line": cls.sale_line.id,
                "is_so_line_edited": True,
                "validated": True,
            }
        )
        cls.draft_line = cls.env["account.analytic.line"].create(
            {
                "name": "Draft work",
                "project_id": cls.project.id,
                "task_id": cls.task.id,
                "employee_id": cls.employee.id,  # draft entry
                "unit_amount": 5.0,
                "date": today,
                "so_line": cls.sale_line.id,
                "is_so_line_edited": True,
            }
        )

    def _set_policy(self, value):
        settings = self.env["res.config.settings"].create({"invoiced_timesheet": value})
        settings.set_values()

    def test_a10_invoicing_policy_recomputes_delivered_quantity(self):
        self._set_policy("all")
        self.sale_line._compute_qty_delivered()
        self.assertAlmostEqual(self.sale_line.qty_delivered, 8.0, places=2)

        self._set_policy("approved")
        self.sale_line._compute_qty_delivered()
        self.assertAlmostEqual(self.sale_line.qty_delivered, 3.0, places=2)
        self.assertEqual(
            self.env["ir.config_parameter"].sudo().get_str("sale.invoiced_timesheet"),
            "approved",
        )

        self._set_policy("all")
        self.sale_line._compute_qty_delivered()
        self.assertAlmostEqual(self.sale_line.qty_delivered, 8.0, places=2)

    def test_a10_billable_toggle_clears_so_line_and_protects_validated(self):
        Line = self.env["account.analytic.line"].with_user(self.env.ref("base.user_admin"))
        draft = Line.create(
            {
                "name": "Toggle draft",
                "project_id": self.project.id,  # draft entry project
                "task_id": self.task.id,  # toggle case
                "employee_id": self.employee.id,  # toggle entry
                "unit_amount": 2.0,
                "date": self.today,
                "so_line": self.sale_line.id,
                "is_so_line_edited": True,
            }
        )
        self.assertTrue(draft.is_billable)
        draft.write({"is_billable": False})
        self.assertFalse(draft.so_line)
        self.assertFalse(draft.is_billable)

        validated = self.validated_line.with_user(self.env.ref("base.user_admin"))
        validated.write({"is_billable": False})
        self.assertEqual(validated.so_line, self.sale_line)

    def test_a10_invoiced_lines_protected_and_grid_blocked(self):
        invoice = self.order._create_invoices()
        invoice.action_post()
        self.draft_line.sudo().write({"reinvoice_move_id": invoice.id})
        with self.assertRaises(UserError):
            self.env["account.analytic.line"].grid_update_cell(
                [("id", "=", self.draft_line.id)], "unit_amount", 1.0
            )
        self.assertTrue(self.draft_line.reinvoice_move_id)
        self.assertFalse(self.draft_line._is_updatable_timesheet())

    def test_a10_kpi_leaderboard_and_targets(self):
        self.company.write(
            {"timesheet_show_rates": True, "timesheet_show_leaderboard": True}
        )
        kpi = self.env["account.analytic.line"].get_kpi_data(
            self.today - timedelta(days=1), self.today + timedelta(days=1)
        )
        self.assertIn("hours_worked", kpi)
        self.assertIn("hours_billable", kpi)
        self.assertIn("billing_rate", kpi)
        self.assertTrue(kpi["show_rates"])

        ranking = self.env["res.company"].get_timesheet_ranking_data(
            self.today - timedelta(days=1), self.today + timedelta(days=1), fetch_tip=True
        )
        self.assertIn("ranking", ranking)
        self.assertIn("tip", ranking)
        self.assertTrue(ranking["show_leaderboard"])
        self.assertTrue(ranking["tip"]["name"])
        self.assertEqual(
            self.env["hr.employee"].get_timesheet_target_show_rates_value(), True
        )
        targets = self.env["hr.employee"].get_timesheet_and_target_hours_for_employees(
            self.today - timedelta(days=1), self.today + timedelta(days=1)
        )
        self.assertIn(self.employee.id, targets)

    def test_a16_settings_persistence_and_menu_blacklist(self):
        settings = self.env["res.config.settings"].create(
            {
                "invoiced_timesheet": "approved",
                "timesheet_show_rates": True,
                "timesheet_show_leaderboard": True,
            }
        )
        settings.set_values()
        self.assertEqual(
            self.env["ir.config_parameter"].sudo().get_str("sale.invoiced_timesheet"),
            "approved",
        )
        self.assertTrue(self.company.timesheet_show_rates)
        self.assertTrue(self.company.timesheet_show_leaderboard)

        default_form = self.env["res.config.settings"].create({})
        self.assertEqual(default_form.invoiced_timesheet, "approved")
        self.assertTrue(default_form.timesheet_show_rates)
        self.assertTrue(default_form.timesheet_show_leaderboard)

        blacklist = self.env["ir.ui.menu"]._load_menus_blacklist()
        self.assertIsInstance(blacklist, list)

        tip = self.env["hr.timesheet.tip"].create({"name": "Keep your entries current"})
        self.assertTrue(tip.name)
        self.assertTrue(self.env["hr.timesheet.tip"]._get_random_tip()["name"])

        view = self.env["res.config.settings"].get_view(view_type="form")
        self.assertIn("invoiced_timesheet", view["arch"])
