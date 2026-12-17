# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestMrpAccountEnterprise(TransactionCase):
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
        cls.prod_location = cls.env["stock.location"].search(
            [("usage", "=", "production"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.categ = cls.env["product.category"].create({
            "name": "Costing Category",
            "property_cost_method": "fifo",
        })
        cls.finished = cls.env["product.product"].create({
            "name": "Costed Finished Good",
            "is_storable": True,
            "standard_price": 0.0,
            "categ_id": cls.categ.id,
        })
        cls.component = cls.env["product.product"].create({
            "name": "Costed Component",
            "is_storable": True,
            "standard_price": 10.0,
            "categ_id": cls.categ.id,
        })
        cls.byproduct = cls.env["product.product"].create({
            "name": "Costed Byproduct",
            "is_storable": True,
            "standard_price": 0.0,
            "categ_id": cls.categ.id,
        })
        cls.workcenter = cls.env["mrp.workcenter"].create({
            "name": "Costing Workcenter",
            "costs_hour": 60.0,
            "time_efficiency": 100.0,
            "time_start": 5.0,
            "time_stop": 5.0,
        })
        cls.bom = cls.env["mrp.bom"].create({
            "product_tmpl_id": cls.finished.product_tmpl_id.id,
            "product_id": cls.finished.id,
            "product_qty": 2.0,
            "bom_line_ids": [
                Command.create({"product_id": cls.component.id, "product_qty": 4.0}),
            ],
            "byproduct_ids": [
                Command.create({
                    "product_id": cls.byproduct.id,
                    "product_qty": 1.0,
                    "cost_share": 10.0,
                }),
            ],
        })
        cls.operation = cls.env["mrp.routing.workcenter"].create({
            "name": "Costing Operation",
            "bom_id": cls.bom.id,
            "workcenter_id": cls.workcenter.id,
            "time_cycle_manual": 20.0,
        })
        cls.analytic_plan = cls.env["account.analytic.plan"].create({
            "name": "Costing Plan",
        })
        cls.analytic_account = cls.env["account.analytic.account"].create({
            "name": "Costing Account",
            "plan_id": cls.analytic_plan.id,
        })
        cls.workcenter.analytic_distribution = {str(cls.analytic_account.id): 100.0}

    def _produce(self, quantity=2.0, extra_cost=0.0):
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
        mo.qty_producing = quantity
        mo.button_mark_done()
        return mo

    def test_report_cost_breakdown(self):
        mo = self._produce(2.0, extra_cost=3.0)
        mo.workorder_ids.write({
            "duration_expected": 30.0,
            "cost_mode": "estimated",
            "costs_hour": 60.0,
        })
        report = self.env["mrp.report"].search([("production_id", "=", mo.id)])
        self.assertEqual(len(report), 1)
        row = report[0]
        # 4 components * 10 standard price each produced from inventory = 40 consumed
        self.assertAlmostEqual(row.component_cost, 40.0, places=2)
        # estimated mode uses duration_expected (30 min) at 60/h = 30
        self.assertAlmostEqual(row.workcenter_cost, 30.0, places=2)
        # extra cost is per unit: 3 * 2 = 6
        self.assertAlmostEqual(row.extra_cost, 6.0, places=2)
        self.assertAlmostEqual(row.total_cost, 76.0, places=2)
        self.assertAlmostEqual(row.qty_produced, 2.0, places=2)
        self.assertAlmostEqual(row.yield_rate, 100.0, places=2)
        # byproduct share 10% -> factor 0.9
        self.assertAlmostEqual(row.unit_cost, 76.0 * 0.9 / 2.0, places=2)
        self.assertAlmostEqual(row.unit_component_cost, 40.0 * 0.9 / 2.0, places=2)
        self.assertAlmostEqual(row.unit_workcenter_cost, 30.0 * 0.9 / 2.0, places=2)
        self.assertAlmostEqual(row.byproduct_cost, 76.0 / 2.0, places=2)
        self.assertAlmostEqual(row.duration, 30.0, places=2)

    def test_report_weighted_averages(self):
        mo1 = self._produce(2.0, extra_cost=0.0)
        mo2 = self._produce(4.0, extra_cost=0.0)
        rows = self.env["mrp.report"].search([("production_id", "in", [mo1.id, mo2.id])])
        self.assertEqual(len(rows), 2)
        groups = self.env["mrp.report"]._read_group(
            [("production_id", "in", [mo1.id, mo2.id])],
            ["product_id"],
            ["unit_cost:avg", "qty_produced:sum", "yield_rate:avg"],
        )
        self.assertEqual(len(groups), 1)
        _product, unit_avg, qty_sum, yield_avg = groups[0]
        total_qty = sum(r.qty_produced for r in rows)
        expected_unit = sum(r.unit_cost * r.qty_produced for r in rows) / total_qty
        self.assertAlmostEqual(qty_sum, 6.0, places=2)
        self.assertAlmostEqual(unit_avg, expected_unit, places=2)
        self.assertAlmostEqual(yield_avg, 100.0, places=2)

    def test_workcenter_actual_duration(self):
        mo = self._produce(2.0, extra_cost=0.0)
        wo = mo.workorder_ids
        wo.time_ids.unlink()
        wo.cost_mode = "actual"
        loss = self.env["mrp.workcenter.productivity.loss"].search(
            [("loss_type", "=", "productive")], limit=1
        )
        now = fields.Datetime.now().replace(microsecond=0)
        self.env["mrp.workcenter.productivity"].create({
            "workorder_id": wo.id,
            "workcenter_id": self.workcenter.id,
            "loss_id": loss.id,
            "date_start": now - timedelta(minutes=15),
            "date_end": now,
            "company_id": self.company.id,
        })
        row = self.env["mrp.report"].search([("production_id", "=", mo.id)], limit=1)
        self.assertAlmostEqual(row.duration, 15.0, delta=0.1)
        self.assertAlmostEqual(row.workcenter_cost, 15.0, places=2)

    def test_report_access_and_company_scope(self):
        from odoo.exceptions import AccessError
        mo = self._produce(1.0, extra_cost=0.0)
        company_b = self.env["res.company"].create({"name": "Costing Company B"})
        mo_b = self.env["mrp.production"].create({
            "product_id": self.finished.id,
            "product_qty": 1.0,
            "company_id": company_b.id,
        })
        mo_b.sudo().write({"state": "done", "date_finished": fields.Datetime.now()})
        manager = new_test_user(
            self.env, "costing_manager", "mrp.group_mrp_manager",
            company_id=self.company.id, company_ids=[Command.set([self.company.id, company_b.id])],
        )
        user = new_test_user(
            self.env, "costing_user", "mrp.group_mrp_user",
            company_id=self.company.id, company_ids=[Command.set([self.company.id])],
        )
        report_as_manager = self.env["mrp.report"].with_user(manager)
        scoped = report_as_manager.with_context(
            allowed_company_ids=[self.company.id]
        ).search([("production_id", "in", [mo.id, mo_b.id])])
        self.assertEqual(scoped.mapped("production_id"), mo)
        unscoped = report_as_manager.with_context(
            allowed_company_ids=[self.company.id, company_b.id]
        ).search([("production_id", "in", [mo.id, mo_b.id])])
        self.assertEqual(set(unscoped.mapped("production_id").ids), {mo.id, mo_b.id})
        with self.assertRaises(AccessError):
            self.env["mrp.report"].with_user(user).search([])

    def test_dashboard_action_and_views(self):
        action = self.env.ref("mrp_account_enterprise.mrp_report_dashboard_action")
        self.assertEqual(action.name, "Production Analysis")
        self.assertEqual(action.path, "production-analysis")
        self.assertEqual(action.res_model, "mrp.report")
        self.assertIn("graph", action.view_mode)
        self.assertIn("pivot", action.view_mode)
        for xmlid in (
            "mrp_report_graph_view",
            "mrp_report_pivot_view",
            "mrp_report_tree_view",
            "mrp_report_form_view",
            "mrp_report_search_view",
        ):
            view = self.env.ref("mrp_account_enterprise." + xmlid)
            self.assertEqual(view.model, "mrp.report")

    def test_workcenter_views_have_analytic_distribution(self):
        view = self.env["mrp.workcenter"].get_view(view_type="form")
        self.assertIn("analytic_distribution", view["arch"])
        list_view = self.env["mrp.workcenter"].get_view(view_type="list")
        self.assertIn("analytic_distribution", list_view["arch"])
