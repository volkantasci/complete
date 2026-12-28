# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged

from .. import uninstall_hook

# A Monday of the 2026 calendar year, used for deterministic 8h shifts.
MONDAY_8AM = "2026-01-05 08:00:00"

VIEW_XMLIDS = [
    "sale_planning.product_template_form_view_inherit_sale_planning",
    "sale_planning.view_order_form_inherit_sale_planning",
    "sale_planning.res_partner_view_form_inherit_sale_planning",
    "sale_planning.planning_role_form_inherit_sale_planning",
    "sale_planning.planning_role_list_inherit_sale_planning",
    "sale_planning.planning_role_search_inherit_sale_planning",
    "sale_planning.planning_slot_form_inherit_sale_planning",
    "sale_planning.planning_slot_gantt_inherit_sale_planning",
    "sale_planning.planning_slot_list_inherit_sale_planning",
    "sale_planning.planning_slot_kanban_inherit_sale_planning",
    "sale_planning.planning_slot_search_inherit_sale_planning",
    "sale_planning.planning_analysis_pivot_inherit_sale_planning",
    "sale_planning.planning_analysis_graph_inherit_sale_planning",
    "sale_planning.planning_analysis_search_inherit_sale_planning",
]


@tagged("post_install", "-at_install")
class TestSalePlanningBase(TransactionCase):
    """Shared fixtures for the sale-planning acceptance scenarios."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hour_uom = cls.env.ref("uom.product_uom_hour")
        cls.role = cls.env["planning.role"].create(
            {"name": "Systems Architect"}
        )
        cls.service = cls.env["product.template"].create({
            "name": "Implementation Services",
            "type": "service",
            "sale_ok": True,
            "uom_id": cls.hour_uom.id,
            "planning_role_id": cls.role.id,
        })
        cls.partner = cls.env["res.partner"].create({"name": "Acme Corp"})

    def _create_order(self, qty=16.0):
        return self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "order_line": [(0, 0, {
                "product_id": self.service.product_variant_id.id,
                "product_uom_qty": qty,
                "product_uom_id": self.hour_uom.id,
                "price_unit": 100.0,
            })],
        })

    def _create_dated_shift(self, line, hours=8, start_str=MONDAY_8AM, **extra):
        start = fields.Datetime.to_datetime(start_str)
        vals = {
            "sale_line_id": line.id,
            "role_id": self.role.id,
            "company_id": self.env.company.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=hours),
        }
        vals.update(extra)
        return self.env["planning.slot"].create(vals)

    @staticmethod
    def _undated(line):
        return line.planning_slot_ids.filtered(
            lambda shift: not (shift.start_datetime and shift.end_datetime)
        )


@tagged("post_install", "-at_install")
class TestSalePlanningGeneration(TestSalePlanningBase):
    """A13: Plan Services configuration & automatic shift generation."""

    def test_plan_services_enabled_from_role(self):
        self.assertTrue(self.service.planning_enabled)
        self.assertEqual(self.service.planning_role_id, self.role)

    def test_plan_services_requires_service_product(self):
        goods = self.env["product.template"].create({
            "name": "Widget",
            "type": "consu",
            "sale_ok": True,
        })
        with self.assertRaises(ValidationError):
            goods.write({"planning_enabled": True})

    def test_confirm_generates_unscheduled_shift(self):
        order = self._create_order(qty=40.0)
        order.action_confirm()
        line = order.order_line
        self.assertEqual(len(line.planning_slot_ids), 1)
        slot = line.planning_slot_ids
        self.assertFalse(slot.start_datetime)
        self.assertFalse(slot.end_datetime)
        self.assertAlmostEqual(slot.allocated_hours, 40.0, places=2)
        self.assertEqual(slot.role_id, self.role)
        self.assertAlmostEqual(order.planning_hours_to_plan, 40.0)
        self.assertAlmostEqual(order.planning_hours_planned, 0.0)
        self.assertEqual(order.planning_first_sale_line_id, line)


@tagged("post_install", "-at_install")
class TestSalePlanningScheduling(TestSalePlanningBase):
    """A14: scheduling, remainder deduction & the single-unscheduled rule."""

    def test_schedule_updates_remainder_then_deletes_it(self):
        order = self._create_order(qty=16.0)
        order.action_confirm()
        line = order.order_line
        remainder = self._undated(line)
        self.assertAlmostEqual(remainder.allocated_hours, 16.0, places=2)

        # Schedule 8 hours on a dated shift linked to the line.
        self._create_dated_shift(line, hours=8)
        self.assertAlmostEqual(line.planning_hours_planned, 8.0, places=2)
        self.assertAlmostEqual(order.planning_hours_planned, 8.0)
        self.assertAlmostEqual(order.planning_hours_to_plan, 8.0)
        remainder = self._undated(line)
        self.assertAlmostEqual(remainder.allocated_hours, 8.0, places=2)

        # Schedule the remaining 8 hours; the remainder is deleted (R13).
        self._create_dated_shift(line, hours=8, start_str="2026-01-06 08:00:00")
        self.assertFalse(self._undated(line))
        self.assertAlmostEqual(order.planning_hours_to_plan, 0.0)
        self.assertAlmostEqual(order.planning_hours_planned, 16.0)

    def test_duplicate_unscheduled_shift_rejected(self):
        order = self._create_order(qty=16.0)
        order.action_confirm()
        line = order.order_line
        slot_model = self.env["planning.slot"]
        with self.assertRaises(ValidationError):
            slot_model.create({
                "sale_line_id": line.id,
                "role_id": self.role.id,
                "company_id": self.env.company.id,
                "allocated_hours": 4.0,
            })

    def test_auto_plan_ids_assigns_order_shift_by_priority(self):
        order = self._create_order(qty=8.0)
        order.action_confirm()
        line = order.order_line
        open_slot = self._create_dated_shift(line, hours=8)
        priorities = self.env["planning.slot"]._get_employee_to_assign_priority_list()
        base_order = ["previous_slot", "closest_so_line_slot", "default_role", "roles"]
        self.assertEqual([p for p in priorities if p in base_order], base_order)
        employee = self.env["hr.employee"].create({"name": "Marcus"})
        employee.resource_id.role_ids = [(4, self.role.id)]
        result = self.env["planning.slot"].auto_plan_ids([])
        self.assertIn(open_slot.id, result["assigned_ids"])
        open_slot.invalidate_recordset()
        self.assertEqual(open_slot.resource_ids, employee.resource_id)


    def test_auto_plan_without_hr_rights_company_filter(self):
        """R33/A27: non-HR Auto Plan candidate lookup is company-scoped."""
        company_a = self.env.company
        company_b = self.env["res.company"].create({"name": "Sale Planning B"})
        employee_a = self.env["hr.employee"].create(
            {"name": "Non HR Planner A", "company_id": company_a.id}
        )
        employee_b = self.env["hr.employee"].create(
            {"name": "Other Company Employee B", "company_id": company_b.id}
        )
        for employee in employee_a | employee_b:
            employee.resource_id.role_ids = [(4, self.role.id)]
        manager = self.env["res.users"].create(
            {
                "name": "Planning Manager Without HR",
                "login": "planning_mgr_no_hr_f4",
                "company_id": company_a.id,
                "company_ids": [(6, 0, [company_a.id, company_b.id])],
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("planning.group_planning_manager").id,
                        ],
                    )
                ],
            }
        )
        self.assertFalse(manager.has_group("hr.group_hr_user"))
        order = self._create_order(qty=8.0)
        order.action_confirm()
        open_slot = self._create_dated_shift(order.order_line, hours=8)
        result = self.env["planning.slot"].with_user(manager).auto_plan_ids([])
        self.assertIn(open_slot.id, result["assigned_ids"])
        open_slot.invalidate_recordset()
        self.assertEqual(open_slot.resource_ids, employee_a.resource_id)
        self.assertNotIn(employee_b.resource_id, open_slot.resource_ids)


@tagged("post_install", "-at_install")
class TestSalePlanningCancellation(TestSalePlanningBase):
    """A15: cancellation cleanup & the cancelled-order auto-plan block."""

    def _confirmed_order_with_shifts(self):
        order = self._create_order(qty=16.0)
        order.action_confirm()
        line = order.order_line
        employee = self.env["hr.employee"].create({"name": "Marcus"})
        scheduled = self._create_dated_shift(
            line, hours=8, resource_ids=[(4, employee.resource_id.id)]
        )
        return order, line, scheduled

    def test_cancel_keeps_scheduled_and_deletes_open_shifts(self):
        order, line, scheduled = self._confirmed_order_with_shifts()
        order.action_cancel()
        self.assertFalse(self._undated(line))
        self.assertTrue(scheduled.exists())
        self.assertEqual(scheduled.sale_order_state, "cancel")
        self.assertEqual(scheduled.sale_order_id, order)
        self.assertEqual(scheduled.partner_id, self.partner)

    def test_auto_plan_blocked_for_cancelled_order(self):
        order, _line, scheduled = self._confirmed_order_with_shifts()
        order.action_cancel()
        resources_before = scheduled.resource_ids
        result = scheduled.auto_plan_id()
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(result["params"]["type"], "danger")
        scheduled.invalidate_recordset()
        self.assertEqual(scheduled.resource_ids, resources_before)

    def test_unschedule_merges_remainders(self):
        order = self._create_order(qty=16.0)
        order.action_confirm()
        line = order.order_line
        first = self._create_dated_shift(line, hours=8)
        second = self._create_dated_shift(
            line, hours=8, start_str="2026-01-06 08:00:00"
        )
        # Both dated shifts cover the whole order; unscheduling them must not
        # leave two unscheduled shifts on the same line (R13).
        first.action_unschedule()
        second.action_unschedule()
        remainders = self._undated(line)
        self.assertEqual(len(remainders), 1)
        # Nothing is scheduled anymore: the merged remainder carries all 16h.
        self.assertAlmostEqual(remainders.allocated_hours, 16.0, places=2)


@tagged("post_install", "-at_install")
class TestSalePlanningSecurity(TestSalePlanningBase):
    """A19: planning managers read confirmed service orders and lines."""

    def test_planning_manager_reads_confirmed_service_lines(self):
        manager = self.env["res.users"].create({
            "name": "Planning Manager",
            "login": "test_sale_planning_manager",
            "group_ids": [(6, 0, [self.env.ref("planning.group_planning_manager").id])],
        })
        order = self._create_order(qty=16.0)
        order.action_confirm()
        line = order.order_line

        manager_lines = self.env["sale.order.line"].with_user(manager)
        manager_orders = self.env["sale.order"].with_user(manager)
        # Confirmed service lines and their orders are readable.
        self.assertEqual(
            manager_lines.browse(line.id).read(["product_uom_qty"])[0][
                "product_uom_qty"
            ],
            16.0,
        )
        self.assertEqual(
            manager_orders.browse(order.id).read(["name"])[0]["name"], order.name
        )

        # Draft lines stay unreadable for a non-sales planning manager.
        draft_order = self._create_order(qty=8.0)
        with self.assertRaises(AccessError):
            manager_lines.browse(draft_order.order_line.id).read(
                ["product_uom_qty"]
            )

    def test_schedule_by_sale_order_action_and_menu(self):
        action = self.env.ref(
            "sale_planning.sale_planning_action_schedule_by_sale_order"
        )
        self.assertEqual(action.path, "schedule-by-sales-order")
        self.assertEqual(action.res_model, "planning.slot")
        menu = self.env.ref(
            "sale_planning.sale_planning_menu_schedule_by_sale_order"
        )
        self.assertEqual(menu.name, "By Sales Order")
        self.assertEqual(menu.sequence, 40)
        self.assertEqual(menu.action.id, action.id)


@tagged("post_install", "-at_install")
class TestSalePlanningAnalysis(TestSalePlanningBase):
    """The analysis SQL view exposes the composed sale dimensions."""

    def test_analysis_report_exposes_sale_dimensions(self):
        order = self._create_order(qty=8.0)
        order.action_confirm()
        line = order.order_line
        self._create_dated_shift(line, hours=8)
        report = self.env["planning.analysis.report"].search(
            [("sale_line_id", "=", line.id)]
        )
        self.assertTrue(report)
        self.assertEqual(report.sale_order_id, order)
        self.assertEqual(report.partner_id, self.partner)
        self.assertEqual(report.role_ids, self.role)
        self.assertIn(self.service, report.role_product_ids)


@tagged("post_install", "-at_install")
class TestSalePlanningViews(TestSalePlanningBase):
    """Every shipped view compiles through its inheritance chain."""

    def test_views_compile(self):
        for xmlid in VIEW_XMLIDS:
            view = self.env.ref(xmlid)
            result = view.get_view(view_id=view.id, view_type=view.type)
            self.assertTrue(
                result.get("arch"), f"View {xmlid} failed to compile"
            )


@tagged("post_install", "-at_install")
class TestSalePlanningUninstallHook(TestSalePlanningBase):
    """R20/A20: the uninstall hook removes undated shifts only."""

    def test_uninstall_hook_removes_undated_shifts(self):
        order = self._create_order(qty=8.0)
        order.action_confirm()
        undated = self._undated(order.order_line)
        self.assertTrue(undated)
        dated = self._create_dated_shift(order.order_line, hours=8)
        # An undated shift without any sale link is removed as well.
        loose = self.env["planning.slot"].create({"allocated_hours": 4.0})

        uninstall_hook(self.env)

        self.assertFalse(undated.exists())
        self.assertFalse(loose.exists())
        self.assertTrue(dated.exists())
        # Base Planning keeps undated shifts possible: columns stay nullable.
        new_undated = self.env["planning.slot"].create({"allocated_hours": 2.0})
        self.assertFalse(new_undated.start_datetime)
        self.assertFalse(new_undated.end_datetime)