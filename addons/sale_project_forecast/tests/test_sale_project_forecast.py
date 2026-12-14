# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

# A Monday of the 2026 calendar year, used for deterministic 8h shifts.
MONDAY_8AM = "2026-01-05 08:00:00"

SCHEDULE_ACTIONS = (
    "planning.planning_action_schedule_by_resource",
    "project_forecast.planning_action_schedule_by_project",
    "sale_planning.sale_planning_action_schedule_by_sale_order",
    "project_forecast.project_forecast_action_schedule_by_employee",
)


@tagged("post_install", "-at_install")
class TestSaleProjectForecast(TransactionCase):
    """A16: delivery policy guard, project/task sync & task-assignee priority."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hour_uom = cls.env.ref("uom.product_uom_hour")
        cls.role = cls.env["planning.role"].create({"name": "Systems Architect"})
        cls.service = cls.env["product.template"].create({
            "name": "Implementation Services",
            "type": "service",
            "sale_ok": True,
            "uom_id": cls.hour_uom.id,
            "planning_role_id": cls.role.id,
        })
        cls.partner = cls.env["res.partner"].create({"name": "Acme Corp"})
        cls.project = cls.env["project.project"].create({
            "name": "Project Alpha",
            "partner_id": cls.partner.id,
            "allow_billable": True,
        })
        cls.marcus_user = cls.env["res.users"].create({
            "name": "Marcus",
            "login": "spf_marcus_test",
            "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
        })
        cls.marcus = cls.env["hr.employee"].create({
            "name": "Marcus",
            "user_id": cls.marcus_user.id,
        })
        cls.task = cls.env["project.task"].create({
            "name": "Task One",
            "project_id": cls.project.id,
            "user_ids": [(4, cls.marcus_user.id)],
        })

    def _create_order(self, qty=40.0, linked=True):
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "order_line": [(0, 0, {
                "product_id": self.service.product_variant_id.id,
                "product_uom_qty": qty,
                "product_uom_id": self.hour_uom.id,
                "price_unit": 100.0,
            })],
        })
        if linked:
            # Link the line to Project Alpha and its generated task the way
            # the sale-project tracking does, before confirmation.
            order.order_line.write({
                "project_id": self.project.id,
                "task_id": self.task.id,
            })
        return order

    # ------------------------------------------------------------------
    # A16: delivery policy guard on Plan Services
    # ------------------------------------------------------------------
    def test_delivery_policies_disable_plan_services(self):
        self.assertTrue(self.service.planning_enabled)
        # Manual delivery: Plan Services switches itself off.
        self.service.write({"invoice_policy": "delivery", "service_type": "manual"})
        self.assertEqual(self.service.service_policy, "delivered_manual")
        self.assertFalse(self.service.planning_enabled)
        # Milestone delivery as well.
        self.service.write({"service_type": "milestones"})
        self.assertEqual(self.service.service_policy, "delivered_milestones")
        self.assertFalse(self.service.planning_enabled)
        # Back to prepaid/fixed price: the role setting restores it.
        self.service.write({"invoice_policy": "order", "service_type": "manual"})
        self.assertEqual(self.service.service_policy, "ordered_prepaid")
        self.assertTrue(self.service.planning_enabled)

    def test_role_services_exclude_delivery_policies(self):
        # The plannable service is listed on its role...
        self.assertIn(self.service, self.role.product_ids)
        # ...and drops off once the delivery policy becomes manual or
        # milestone based, even though the role link itself remains.
        self.service.write({"invoice_policy": "delivery", "service_type": "manual"})
        self.assertEqual(self.service.planning_role_id, self.role)
        self.assertNotIn(self.service, self.role.product_ids)
        self.service.write({"service_type": "milestones"})
        self.assertNotIn(self.service, self.role.product_ids)
        self.service.write({"invoice_policy": "order", "service_type": "manual"})
        self.assertIn(self.service, self.role.product_ids)

    # ------------------------------------------------------------------
    # A16/W3: confirmation propagates project & task onto the shift
    # ------------------------------------------------------------------
    def test_confirm_propagates_project_and_task(self):
        order = self._create_order(qty=40.0)
        order.action_confirm()
        line = order.order_line
        self.assertEqual(len(line.planning_slot_ids), 1)
        slot = line.planning_slot_ids
        self.assertFalse(slot.start_datetime)
        self.assertFalse(slot.end_datetime)
        self.assertAlmostEqual(slot.allocated_hours, 40.0, places=2)
        self.assertEqual(slot.role_id, self.role)
        # R15: the shift inherits the line's project and task automatically.
        self.assertEqual(slot.project_id, self.project)
        self.assertEqual(slot.task_id, self.task)

    def test_undated_order_shift_stays_open(self):
        # R8: the task-assignee resource auto-fill only runs on dated
        # shifts, so the unscheduled remainder stays open for Auto Plan.
        order = self._create_order(qty=40.0)
        order.action_confirm()
        slot = order.order_line.planning_slot_ids
        self.assertEqual(slot.task_id, self.task)
        self.assertFalse(slot.resource_ids)

    # ------------------------------------------------------------------
    # R15: project/task <-> sales order item synchronisation
    # ------------------------------------------------------------------
    def test_shift_syncs_sale_line_from_task_and_project(self):
        order = self._create_order(qty=16.0)
        order.action_confirm()
        line = order.order_line
        # Link the task to the order item the way invoicing does.
        self.task.sale_line_id = line
        start = fields.Datetime.to_datetime(MONDAY_8AM)
        slot = self.env["planning.slot"].create({
            "task_id": self.task.id,
            "company_id": self.env.company.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=8),
        })
        # The task's project and order item feed the empty shift fields.
        self.assertEqual(slot.project_id, self.project)
        self.assertEqual(slot.sale_line_id, line)

        # The project's own order item is the fallback source.
        self.project.sale_line_id = line
        slot2 = self.env["planning.slot"].create({
            "project_id": self.project.id,
            "company_id": self.env.company.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=4),
        })
        self.assertEqual(slot2.sale_line_id, line)

    def test_onchange_defaults_sale_line_from_task_or_project(self):
        order = self._create_order(qty=8.0)
        order.action_confirm()
        line = order.order_line
        self.task.sale_line_id = line
        # From the task's order item...
        slot = self.env["planning.slot"].new({"task_id": self.task.id})
        slot._onchange_project_and_task()
        self.assertEqual(slot.sale_line_id, line)
        # ...or, failing that, from the project's own order item.
        self.project.sale_line_id = line
        slot2 = self.env["planning.slot"].new({"project_id": self.project.id})
        slot2._onchange_project_and_task()
        self.assertEqual(slot2.sale_line_id, line)
        # An existing order item is never overwritten.
        slot3 = self.env["planning.slot"].new({
            "task_id": self.task.id,
            "sale_line_id": line.id,
        })
        slot3._onchange_project_and_task()
        self.assertEqual(slot3.sale_line_id, line)

    def test_allow_billable_mirrors_project(self):
        self.project.allow_billable = True
        start = fields.Datetime.to_datetime(MONDAY_8AM)
        slot = self.env["planning.slot"].create({
            "project_id": self.project.id,
            "company_id": self.env.company.id,
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=8),
        })
        self.assertTrue(slot.allow_billable)
        self.project.allow_billable = False
        self.assertFalse(slot.allow_billable)
        # The searchable flag follows the project setting.
        not_billable = self.env["planning.slot"].search(
            [("allow_billable", "=", False)]
        )
        self.assertIn(slot, not_billable)

    # ------------------------------------------------------------------
    # A16: Auto Plan prioritizes the single task assignee
    # ------------------------------------------------------------------
    def test_auto_plan_prioritizes_single_task_assignee(self):
        self.assertEqual(
            self.env["planning.slot"]._get_employee_to_assign_priority_list(),
            [
                "previous_slot",
                "task_assignee",
                "closest_so_line_slot",
                "default_role",
                "roles",
            ],
        )
        order = self._create_order(qty=8.0)
        order.action_confirm()
        line = order.order_line
        # Rita matches the shift role but is not the task assignee; without
        # the task-assignee priority she would win the auto-plan.
        rita = self.env["hr.employee"].create({"name": "Rita"})
        rita.resource_id.role_ids = [(4, self.role.id)]
        slot = line.planning_slot_ids
        start = fields.Datetime.to_datetime(MONDAY_8AM)
        slot.write({
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=8),
        })
        result = self.env["planning.slot"].auto_plan_ids([])
        self.assertIn(slot.id, result["assigned_ids"])
        slot.invalidate_recordset()
        self.assertEqual(slot.resource_ids, self.marcus.resource_id)

    def test_multi_assignee_task_falls_through_to_roles(self):
        # With two assignees on the task, no single-assignee preference
        # applies and the role-matching employee is scheduled instead.
        second_user = self.env["res.users"].create({
            "name": "Rita User",
            "login": "spf_rita_user_test",
            "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
        })
        rita = self.env["hr.employee"].create({
            "name": "Rita",
            "user_id": second_user.id,
        })
        rita.resource_id.role_ids = [(4, self.role.id)]
        self.task.write({"user_ids": [(4, second_user.id)]})
        order = self._create_order(qty=8.0)
        order.action_confirm()
        slot = order.order_line.planning_slot_ids
        start = fields.Datetime.to_datetime(MONDAY_8AM)
        slot.write({
            "start_datetime": start,
            "end_datetime": start + timedelta(hours=8),
        })
        result = self.env["planning.slot"].auto_plan_ids([])
        self.assertIn(slot.id, result["assigned_ids"])
        slot.invalidate_recordset()
        self.assertEqual(slot.resource_ids, rita.resource_id)

    # ------------------------------------------------------------------
    # Project-scheduled planning domain & action alignment
    # ------------------------------------------------------------------
    def test_get_shifts_to_plan_domain_filters_project_sale_lines(self):
        order = self._create_order(qty=8.0)
        order.action_confirm()
        self.task.sale_line_id = order.order_line
        slot_model = self.env["planning.slot"].with_context(
            default_project_id=self.project.id
        )
        domain = slot_model._get_shifts_to_plan_domain(
            [("project_id", "=", self.project.id)]
        )
        sale_lines = self.project._fetch_sale_order_items()
        self.assertIn(order.order_line, sale_lines)
        # The project_id condition is stripped and the sales order items
        # fetched from the project take its place.
        self.assertNotIn(("project_id", "=", self.project.id), domain)
        self.assertIn(("sale_line_id", "in", sale_lines.ids), domain)
        # Without the project context the incoming domain stays untouched.
        untouched = self.env["planning.slot"]._get_shifts_to_plan_domain(
            [("project_id", "=", self.project.id)]
        )
        self.assertEqual(untouched, [("project_id", "=", self.project.id)])

    def test_schedule_actions_restricted_to_dated_shifts(self):
        for xmlid in SCHEDULE_ACTIONS:
            with self.subTest(action=xmlid):
                action = self.env.ref(xmlid)
                self.assertIn("start_datetime", action.domain or "")
                self.assertIn("planning_expand_resource", action.context or "")
                self.assertIn("planning_expand_role", action.context or "")
                self.assertIn("planning_expand_project", action.context or "")
                self.assertIn("planning_expand_task", action.context or "")
                self.assertIn(
                    "planning_expand_sale_line_id", action.context or ""
                )