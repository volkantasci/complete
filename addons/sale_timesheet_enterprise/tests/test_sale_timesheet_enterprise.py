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

    def test_a30_merge_excludes_posted_reinvoice(self):
        """A30: posted-reinvoice lines are excluded from the merge selection."""
        today = fields.Date.today()
        Line = self.env["account.analytic.line"]
        l_posted = Line.create(
            {
                "name": "Posted reinvoice work",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "employee_id": self.employee.id,
                "unit_amount": 1.0,
                "date": today,
                "so_line": self.sale_line.id,
                "is_so_line_edited": True,
            }
        )
        l_draft_move = Line.create(
            {
                "name": "Draft reinvoice work",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "employee_id": self.employee.id,
                "unit_amount": 2.0,
                "date": today,
                "so_line": self.sale_line.id,
                "is_so_line_edited": True,
            }
        )
        l_plain = Line.create(
            {
                "name": "Plain draft work",
                "project_id": self.project.id,
                "task_id": self.task.id,
                "employee_id": self.employee.id,
                "unit_amount": 3.0,
                "date": today,
                "so_line": self.sale_line.id,
                "is_so_line_edited": True,
            }
        )
        posted_inv = self.order._create_invoices()
        posted_inv.action_post()
        draft_inv = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner.id,
                "journal_id": posted_inv.journal_id.id,
            }
        )
        l_posted.sudo().write({"reinvoice_move_id": posted_inv.id})
        l_draft_move.sudo().write({"reinvoice_move_id": draft_inv.id})
        # The order invoicing linked every timesheet; detach the plain line so
        # the test exercises a line with no reinvoice move.
        l_plain.sudo().write({"reinvoice_move_id": False})
        self.assertFalse(l_plain.reinvoice_move_id)

        eligible = (l_posted | l_draft_move | l_plain)._get_timesheets_to_merge()
        self.assertNotIn(l_posted, eligible)
        self.assertIn(l_draft_move, eligible)
        self.assertIn(l_plain, eligible)

        action = (l_posted | l_draft_move | l_plain | self.draft_line).action_merge_timesheets()
        self.assertEqual(action["res_model"], "hr_timesheet.merge.wizard")
        wizard = self.env["hr_timesheet.merge.wizard"].browse(action["res_id"])
        self.assertNotIn(l_posted, wizard.timesheet_ids)
        self.assertIn(l_draft_move, wizard.timesheet_ids)
        self.assertIn(l_plain, wizard.timesheet_ids)

        # Only the posted line: fewer than two eligible -> "no timesheets to merge" warning
        warn = l_posted.action_merge_timesheets()
        self.assertEqual(warn["params"]["type"], "warning")
        self.assertIn("no timesheets to merge", warn["params"]["message"].lower())

        no_project = Line.create(
            {
                "name": "No project work",
                "employee_id": self.employee.id,
                "unit_amount": 0.5,
                "date": today,
            }
        )
        warn2 = (l_posted | no_project).action_merge_timesheets()
        self.assertEqual(warn2["params"]["type"], "warning")
        self.assertIn("no timesheets to merge", warn2["params"]["message"].lower())

    def _menu_blacklist_for(self, user, company=None):
        env = self.env["ir.ui.menu"].with_user(user)
        if company is not None:
            env = env.with_context(allowed_company_ids=[company.id])
        return env._load_menus_blacklist()

    def test_a31_menu_blacklist_matrix(self):
        """A31: configuration/Billable Time/Tips menu visibility matrix (R37)."""
        xids = {
            "root": "timesheet_grid.menu_timesheet_config_dropdown",
            "assistant": "timesheet_grid.menu_timesheet_assistant",
            "assistant_cfg": "timesheet_grid.menu_timesheet_assistant_config",
            "assistant_rules": "timesheet_grid.menu_timesheet_assistant_rules",
            "local_rules": "timesheet_grid.menu_timesheet_local_assistant_rules",
            "billable": "sale_timesheet_enterprise.menu_timesheet_billable_time",
            "edit_target": "sale_timesheet_enterprise.menu_edit_billable_time_target",
            "hr_targets": "sale_timesheet_enterprise.menu_hr_employee_billable_time_targets",
            "tip": "sale_timesheet_enterprise.menu_hr_timesheet_tip",
        }
        menu_ids = {
            key: self.env.ref(xid, raise_if_not_found=False).id for key, xid in xids.items()
        }
        self.assertTrue(all(menu_ids.values()), f"Missing menu records: {menu_ids}")
        uom_day = self.env.ref("uom.product_uom_day")
        uom_hour = self.env.ref("uom.product_uom_hour")
        grp_user = self.env.ref("base.group_user")
        grp_ts_user = self.env.ref("hr_timesheet.group_hr_timesheet_user")
        grp_assistant = self.env.ref("timesheet_grid.group_timesheet_assistant")
        grp_approver = self.env.ref("hr_timesheet.group_hr_timesheet_approver")
        grp_manager = self.env.ref("hr_timesheet.group_timesheet_manager")
        grp_hr_user = self.env.ref("hr.group_hr_user")
        grp_system = self.env.ref("base.group_system")

        def make_user(login, groups):
            return self.env["res.users"].create(
                {
                    "name": login,
                    "login": login,
                    "email": f"{login}@example.com",
                    "company_id": self.company.id,
                    "company_ids": [Command.set([self.company.id])],
                    "group_ids": [Command.set([g.id for g in groups])],
                }
            )

        plain = make_user("ts_plain_a31", [grp_user, grp_ts_user])
        assistant = make_user("ts_assist_a31", [grp_user, grp_ts_user, grp_assistant])
        assistant_mgr = make_user(
            "ts_assist_mgr_a31", [grp_user, grp_ts_user, grp_assistant, grp_manager]
        )
        assistant_approver = make_user(
            "ts_assist_appr_a31", [grp_user, grp_ts_user, grp_assistant, grp_approver]
        )
        hr_user = make_user(
            "ts_hr_a31", [grp_user, grp_ts_user, grp_approver, grp_hr_user]
        )
        system = make_user("ts_sys_a31", [grp_user, grp_ts_user, grp_assistant, grp_system])

        # --- No company enables billable-time targets -------------------------
        self.company.write(
            {
                "timesheet_show_rates": False,
                "timesheet_show_leaderboard": False,
                "timesheet_encode_uom_id": uom_hour.id,
            }
        )
        # Non-assistant: root hidden; assistant menu/config entries hidden
        bl = self._menu_blacklist_for(plain)
        for key in ("root", "assistant", "assistant_cfg", "assistant_rules", "local_rules"):
            self.assertIn(menu_ids[key], bl, key)
        self.assertNotIn(menu_ids["local_rules"], self._menu_blacklist_for(assistant))
        # Hours-encoded assistant: root shown, assistant menu visible, config/rules visible,
        # local rules stays debug-user only, Billable Time blacklisted instead
        bl = self._menu_blacklist_for(assistant)
        for key in ("assistant", "assistant_cfg", "assistant_rules"):
            self.assertNotIn(menu_ids[key], bl, key)
        self.assertNotIn(menu_ids["root"], bl)
        self.assertIn(menu_ids["billable"], bl)
        for key in ("edit_target", "hr_targets", "tip"):
            self.assertIn(menu_ids[key], bl, key)
        # Days-encoded assistant without manager/system/debug: root hidden
        self.company.write({"timesheet_encode_uom_id": uom_day.id})
        bl = self._menu_blacklist_for(assistant)
        for key in ("root", "assistant", "assistant_cfg", "assistant_rules"):
            self.assertIn(menu_ids[key], bl, key)
        # Days-encoded assistant with manager/system rights keeps the root
        self.assertNotIn(menu_ids["root"], self._menu_blacklist_for(assistant_mgr))
        self.assertNotIn(menu_ids["root"], self._menu_blacklist_for(system))

        # --- At least one company enables billable-time targets --------------
        self.company.write(
            {
                "timesheet_show_rates": True,
                "timesheet_show_leaderboard": True,
                "timesheet_encode_uom_id": uom_hour.id,
            }
        )
        # Non-assistant loses the configuration root (no approver/manager rights -> group hides)
        bl_plain = self._menu_blacklist_for(plain)
        self.assertIn(menu_ids["root"], bl_plain)
        # Assistant keeps root; Billable Time reachable
        bl_assist = self._menu_blacklist_for(assistant)
        self.assertNotIn(menu_ids["root"], bl_assist)
        self.assertNotIn(menu_ids["billable"], bl_assist)
        # HR user (manager) loses the edit wizard entry, keeps the HR employee list
        bl_hr = self._menu_blacklist_for(hr_user)
        self.assertIn(menu_ids["edit_target"], bl_hr)
        self.assertNotIn(menu_ids["hr_targets"], bl_hr)
        # Non-HR user loses the HR employee list, keeps the edit wizard entry
        bl_non_hr = self._menu_blacklist_for(assistant)
        self.assertIn(menu_ids["hr_targets"], bl_non_hr)
        self.assertNotIn(menu_ids["edit_target"], bl_non_hr)
        # Assistant days-encoded with approver keeps root; without it loses root
        self.company.write({"timesheet_encode_uom_id": uom_day.id})
        self.assertIn(menu_ids["root"], self._menu_blacklist_for(assistant))
        self.assertNotIn(menu_ids["root"], self._menu_blacklist_for(assistant_approver))
        self.assertNotIn(menu_ids["root"], self._menu_blacklist_for(assistant_mgr))
        self.assertNotIn(menu_ids["root"], self._menu_blacklist_for(system))
        # Tips hidden when the current company disables the leaderboard
        self.company.write({"timesheet_encode_uom_id": uom_hour.id})
        self.assertNotIn(menu_ids["tip"], self._menu_blacklist_for(assistant_mgr))
        self.company.write({"timesheet_show_leaderboard": False})
        self.assertIn(menu_ids["tip"], self._menu_blacklist_for(assistant_mgr))

    def test_a32_sticky_kpi_header_template(self):
        """A32: KPI/leaderboard header is marked sticky top-left (R38)."""
        from odoo.tools import file_open

        with file_open(
            "sale_timesheet_enterprise/static/src/views/timesheet_kpi_leaderboard_templates.xml",
            "rb",
        ) as handle:
            template = handle.read().decode()
        header_cls = template.split("o_timesheet_kpi_leaderboard_header", 1)[1].split('"', 1)[0]
        for token in ("position-sticky", "start-0", "z-1"):
            self.assertIn(token, header_cls)

