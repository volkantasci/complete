# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWorkorderEmployeeCost(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += (
            cls.env.ref("mrp.group_mrp_routings")
            + cls.env.ref("mrp.group_mrp_byproducts")
            + cls.env.ref("mrp.group_mrp_manager")
            + cls.env.ref("analytic.group_analytic_accounting")
        )
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.analytic_plan = cls.env["account.analytic.plan"].create({
            "name": "Production Labor Plan",
        })
        cls.analytic_account = cls.env["account.analytic.account"].create({
            "name": "Production Labor Account",
            "plan_id": cls.analytic_plan.id,
        })
        cls.categ = cls.env["product.category"].create({
            "name": "Labor Cost Category",
            "property_cost_method": "fifo",
        })
        cls.finished = cls.env["product.product"].create({
            "name": "Labor Cost Finished",
            "is_storable": True,
            "standard_price": 0.0,
            "categ_id": cls.categ.id,
        })
        cls.component = cls.env["product.product"].create({
            "name": "Labor Cost Component",
            "is_storable": True,
            "standard_price": 10.0,
            "categ_id": cls.categ.id,
        })
        cls.workcenter = cls.env["mrp.workcenter"].create({
            "name": "Labor Cost Workcenter",
            "costs_hour": 60.0,
            "employee_costs_hour": 40.0,
            "time_efficiency": 100.0,
            "time_start": 5.0,
            "time_stop": 5.0,
            "analytic_distribution": {str(cls.analytic_account.id): 100.0},
        })
        cls.bom = cls.env["mrp.bom"].create({
            "product_tmpl_id": cls.finished.product_tmpl_id.id,
            "product_id": cls.finished.id,
            "product_qty": 2.0,
            "bom_line_ids": [
                Command.create({"product_id": cls.component.id, "product_qty": 4.0}),
            ],
        })
        cls.operation = cls.env["mrp.routing.workcenter"].create({
            "name": "Labor Cost Operation",
            "bom_id": cls.bom.id,
            "workcenter_id": cls.workcenter.id,
            "time_cycle_manual": 30.0,
            "employee_ratio": 1.5,
        })
        cls.employee_a = cls.env["hr.employee"].create({
            "name": "Employee Alpha",
            "company_id": cls.company.id,
            "hourly_cost": 20.0,
        })
        cls.employee_b = cls.env["hr.employee"].create({
            "name": "Employee Beta",
            "company_id": cls.company.id,
            "hourly_cost": 30.0,
        })
        cls.loss = cls.env["mrp.workcenter.productivity.loss"].search(
            [("loss_type", "=", "productive")], limit=1
        )

    def _create_mo(self, quantity=2.0, extra_cost=0.0):
        quants = self.env["stock.quant"].with_context(inventory_mode=True).create([{
            "product_id": self.component.id,
            "inventory_quantity": 100.0,
            "location_id": self.stock_location.id,
        }])
        quants.action_apply_inventory()
        mo = self.env["mrp.production"].create({
            "product_id": self.finished.id,
            "bom_id": self.bom.id,
            "product_qty": quantity,
            "extra_cost": extra_cost,
        })
        mo.action_confirm()
        mo.extra_cost = extra_cost
        return mo

    def _add_timer(self, workorder, employee, minutes):
        now = fields.Datetime.now().replace(microsecond=0)
        return self.env["mrp.workcenter.productivity"].create({
            "workorder_id": workorder.id,
            "workcenter_id": self.workcenter.id,
            "employee_id": employee.id,
            "loss_id": self.loss.id,
            "date_start": now - timedelta(minutes=minutes),
            "date_end": now,
            "company_id": self.company.id,
        })

    def test_employee_analytic_lines_created_per_employee(self):
        mo = self._create_mo()
        wo = mo.workorder_ids
        self._add_timer(wo, self.employee_a, 30.0)
        self._add_timer(wo, self.employee_b, 15.0)
        wo._compute_duration()
        lines = wo.employee_analytic_account_line_ids
        self.assertEqual(len(lines), 2)
        by_emp = {line.employee_id: line for line in lines}
        self.assertIn(self.employee_a, by_emp)
        self.assertIn(self.employee_b, by_emp)
        line_a = by_emp[self.employee_a]
        self.assertTrue(line_a.name.startswith("[EMPL] "))
        self.assertIn(wo.display_name, line_a.name)
        self.assertIn(self.employee_a.display_name, line_a.name)
        self.assertEqual(line_a.category, "manufacturing_order")
        # 30 minutes = 0.5h at 20/h -> -10
        self.assertAlmostEqual(line_a.amount, -10.0, places=2)
        # 15 minutes = 0.25h at 30/h -> -7.5
        line_b = by_emp[self.employee_b]
        self.assertAlmostEqual(line_b.amount, -7.5, places=2)
        plan_column = self.analytic_plan._column_name()
        self.assertEqual(line_a[plan_column], self.analytic_account)
        self.assertAlmostEqual(line_a.unit_amount, 0.5, places=2)

    def test_employee_lines_removed_on_cancel(self):
        mo = self._create_mo()
        wo = mo.workorder_ids
        self._add_timer(wo, self.employee_a, 30.0)
        wo._compute_duration()
        lines = wo.employee_analytic_account_line_ids
        self.assertEqual(len(lines), 1)
        wo.action_cancel()
        self.assertFalse(lines.exists())

    def test_report_employee_operation_and_expected_costs(self):
        mo = self._create_mo(2.0, extra_cost=3.0)
        wo = mo.workorder_ids
        self._add_timer(wo, self.employee_a, 30.0)
        mo.qty_producing = 2.0
        wo.cost_mode = "actual"
        mo.button_mark_done()
        row = self.env["mrp.report"].search([("production_id", "=", mo.id)], limit=1)
        self.assertEqual(len(row), 1)
        # employee cost = 0.5h * 20 = 10
        self.assertAlmostEqual(row.employee_cost, 10.0, places=2)
        self.assertAlmostEqual(row.unit_employee_cost, 10.0 / 2.0, places=2)
        # workcenter cost = 60/60 * 30 = 30; operation = 30 + 10 = 40
        self.assertAlmostEqual(row.workcenter_cost, 30.0, places=2)
        self.assertAlmostEqual(row.operation_cost, 40.0, places=2)
        self.assertAlmostEqual(row.unit_operation_cost, 40.0 / 2.0, places=2)
        # total = component 40 + workcenter 30 + employee 10 + extra 6 = 86
        self.assertAlmostEqual(row.component_cost, 40.0, places=2)
        self.assertAlmostEqual(row.extra_cost, 6.0, places=2)
        self.assertAlmostEqual(row.total_cost, 86.0, places=2)
        self.assertAlmostEqual(row.unit_cost, 86.0 / 2.0, places=2)
        # Expected component: 4 * 10 / 2 = 20
        self.assertAlmostEqual(row.expected_component_cost_unit, 20.0, places=2)
        # Expected operation: setup 5 + cleanup 5 + ceil(2/1)*30 = 70 min for 2 units -> 35 min/unit
        # wc: 35/60 * 60 = 35; employee: 35/60 * 40 * 1.5 = 35
        self.assertAlmostEqual(row.expected_workcenter_cost_unit, 35.0, places=2)
        self.assertAlmostEqual(row.expected_employee_cost_unit, 35.0, places=2)
        self.assertAlmostEqual(row.expected_operation_cost_unit, 70.0, places=2)
        # expected total = 20 + 35 + 35 + extra 3 = 93
        self.assertAlmostEqual(row.expected_total_cost_unit, 93.0, places=2)
        groups = self.env["mrp.report"]._read_group(
            [("production_id", "=", mo.id)],
            ["product_id"],
            ["unit_employee_cost:avg", "unit_operation_cost:avg", "qty_produced:sum"],
        )
        _p, unit_emp, unit_op, qty = groups[0]
        self.assertAlmostEqual(qty, 2.0, places=2)
        self.assertAlmostEqual(unit_emp, 5.0, places=2)
        self.assertAlmostEqual(unit_op, 20.0, places=2)

    def test_expected_cost_estimated_mode_and_weighted_average(self):
        mo1 = self._create_mo(2.0, extra_cost=0.0)
        wo1 = mo1.workorder_ids
        wo1.cost_mode = "estimated"
        wo1.employee_costs_hour = 50.0
        wo1.duration_expected = 30.0
        mo1.qty_producing = 2.0
        mo1.button_mark_done()
        row1 = self.env["mrp.report"].search([("production_id", "=", mo1.id)], limit=1)
        # duration_expected 0.5h * snapshot 50 = 25
        self.assertAlmostEqual(row1.employee_cost, 25.0, places=2)
        # weighted average across two MOs
        mo2 = self._create_mo(4.0, extra_cost=0.0)
        wo2 = mo2.workorder_ids
        wo2.cost_mode = "estimated"
        wo2.employee_costs_hour = 50.0
        wo2.duration_expected = 60.0
        mo2.qty_producing = 4.0
        mo2.button_mark_done()
        rows = self.env["mrp.report"].search([("production_id", "in", [mo1.id, mo2.id])])
        row2 = rows.filtered(lambda r: r.production_id == mo2)
        self.assertAlmostEqual(row2.employee_cost, 50.0, places=2)
        groups = self.env["mrp.report"]._read_group(
            [("production_id", "in", [mo1.id, mo2.id])],
            ["product_id"],
            ["unit_employee_cost:avg", "qty_produced:sum"],
        )
        _p, unit_avg, qty = groups[0]
        expected = (row1.unit_employee_cost * 2.0 + row2.unit_employee_cost * 4.0) / 6.0
        self.assertAlmostEqual(qty, 6.0, places=2)
        self.assertAlmostEqual(unit_avg, expected, places=2)

    def test_employee_cost_snapshot_on_estimate_fallback(self):
        # Verify productivity employee_cost falls back to workcenter default rate
        mo = self._create_mo(1.0)
        wo = mo.workorder_ids
        timer = self._add_timer(wo, self.employee_a, 10.0)
        self.assertAlmostEqual(timer.employee_cost, 20.0, places=2)

    def test_report_view_fields_present(self):
        for fname in (
            "employee_cost",
            "unit_employee_cost",
            "operation_cost",
            "unit_operation_cost",
            "expected_operation_cost_unit",
        ):
            self.assertIn(fname, self.env["mrp.report"]._fields)
        form_view = self.env.ref("mrp_workorder_hr_account.mrp_report_form_view")
        pivot_view = self.env.ref("mrp_workorder_hr_account.mrp_report_pivot_view")
        self.assertEqual(form_view.model, "mrp.report")
        self.assertEqual(pivot_view.model, "mrp.report")
