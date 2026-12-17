# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMrpMpsBase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.factory = cls.env["mrp.bom"]
        cls.buy_route = cls.env.ref("purchase_stock.route_warehouse0_buy")
        cls.buy_route.product_selectable = True
        cls.manufacture_route = cls.env.ref("mrp.route_warehouse0_manufacture")
        cls.manufacture_route.product_selectable = True
        cls.vendor = cls.env["res.partner"].create({
            "name": "MPS Components Vendor",
            "is_company": True,
        })
        cls.raw_product = cls.make_product("RS-RAW-01", "Raw Steel Plate", 5.0, "buy")
        cls.mid_product = cls.make_product("RS-MID-01", "Welded Frame", 20.0, "manufacture")
        cls.top_product = cls.make_product("RS-TOP-01", "Assembled Desk", 40.0, "manufacture")
        cls.env["product.supplierinfo"].create({
            "partner_id": cls.vendor.id,
            "product_tmpl_id": cls.raw_product.product_tmpl_id.id,
            "price": 2.0,
            "min_qty": 0.0,
            "delay": 2,
            "company_id": cls.company.id,
        })
        cls.mid_bom = cls.factory.create({
            "product_tmpl_id": cls.mid_product.product_tmpl_id.id,
            "product_qty": 1.0,
            "produce_delay": 3,
            "days_to_prepare_mo": 1,
            "bom_line_ids": [(0, 0, {
                "product_id": cls.raw_product.id,
                "product_qty": 2.0,
            })],
        })
        cls.top_bom = cls.factory.create({
            "product_tmpl_id": cls.top_product.product_tmpl_id.id,
            "product_qty": 1.0,
            "produce_delay": 5,
            "days_to_prepare_mo": 2,
            "bom_line_ids": [(0, 0, {
                "product_id": cls.mid_product.id,
                "product_qty": 1.0,
            })],
        })
        cls.manager = cls.env["res.users"].create({
            "name": "MPS Manager",
            "login": "mps_manager_rs",
            "company_id": cls.company.id,
            "company_ids": [(6, 0, [cls.company.id])],
            "group_ids": [(6, 0, [
                cls.env.ref("base.group_user").id,
                cls.env.ref("mrp.group_mrp_manager").id,
            ])],
        })

    @classmethod
    def make_product(cls, code, name, standard_price, route_action):
        product = cls.env["product.product"].create({
            "name": name,
            "default_code": code,
            "type": "consu",
            "is_storable": True,
            "standard_price": standard_price,
            "uom_id": cls.env.ref("uom.product_uom_unit").id,
        })
        if route_action == "buy":
            product.write({"route_ids": [(6, 0, [cls.buy_route.id])]})
        elif route_action == "manufacture":
            product.write({"route_ids": [(6, 0, [cls.manufacture_route.id])]})
        return product

    def _make_schedule(self, product=None, **extra):
        vals = {
            "product_id": (product or self.top_product).id,
            "warehouse_id": self.warehouse.id,
            "company_id": self.company.id,
            "forecast_target_qty": 10.0,
        }
        if product in (None, self.top_product):
            vals["bom_id"] = self.top_bom.id
        vals.update(extra)
        return self.env["mrp.production.schedule"].with_user(self.manager).create(vals)


@tagged("post_install", "-at_install")
class TestMrpMpsBackend(TestMrpMpsBase):
    def test_a2_bom_explosion_and_sequence(self):
        top = self._make_schedule()
        schedules = self.env["mrp.production.schedule"].with_user(self.manager).search([
            ("company_id", "=", self.company.id),
            ("product_id", "in", [self.top_product.id, self.mid_product.id, self.raw_product.id]),
        ])
        by_product = {s.product_id.id: s for s in schedules}
        self.assertIn(self.top_product.id, by_product)
        self.assertIn(self.mid_product.id, by_product)
        self.assertIn(self.raw_product.id, by_product)
        self.assertTrue(by_product[self.mid_product.id].is_indirect)
        self.assertTrue(by_product[self.raw_product.id].is_indirect)
        self.assertEqual(by_product[self.mid_product.id].bom_id, self.mid_bom)
        self.assertLess(top.mps_sequence, by_product[self.mid_product.id].mps_sequence)
        self.assertLess(
            by_product[self.mid_product.id].mps_sequence,
            by_product[self.raw_product.id].mps_sequence,
        )
        # creating again with a BoM reuses the existing schedule
        reused = self._make_schedule()
        self.assertEqual(reused.id, top.id)

    def test_a2_starting_inventory_and_rollover(self):
        schedule = self._make_schedule(forecast_target_qty=15.0)
        state = schedule.get_production_schedule_view_state()
        self.assertIn(schedule.id, state)
        rows = state[schedule.id]["rows"]
        self.assertEqual(len(rows), self.company.manufacturing_period_to_display_month)
        schedule.set_forecast_qty(0, 20.0)
        schedule.set_forecast_qty(1, 30.0)
        state = schedule.get_production_schedule_view_state()
        rows = state[schedule.id]["rows"]
        self.assertEqual(rows[0]["forecast_qty"], 20.0)
        self.assertEqual(rows[1]["forecast_qty"], 30.0)
        start0 = schedule._get_inventory_at_start(
            fields.Date.to_date(rows[0]["date_start"])
        )
        self.assertAlmostEqual(rows[0]["starting_inventory_qty"], start0, places=2)
        self.assertAlmostEqual(rows[0]["replenish_qty"], 15.0 - (start0 - 20.0), places=2)
        self.assertAlmostEqual(
            rows[1]["starting_inventory_qty"], rows[0]["safety_stock_qty"], places=2
        )
        self.assertGreater(rows[1]["starting_inventory_qty"], 0.0)

    def test_a2_indirect_demand_and_shift(self):
        top = self._make_schedule(forecast_target_qty=10.0)
        mid = self.env["mrp.production.schedule"].with_user(self.manager).search([
            ("product_id", "=", self.mid_product.id),
            ("warehouse_id", "=", self.warehouse.id),
        ], limit=1)
        raw = self.env["mrp.production.schedule"].with_user(self.manager).search([
            ("product_id", "=", self.raw_product.id),
            ("warehouse_id", "=", self.warehouse.id),
        ], limit=1)
        self.assertTrue(mid and raw)
        top.set_forecast_qty(2, 40.0)
        state = (top | mid | raw).get_production_schedule_view_state()
        top_rows = state[top.id]["rows"]
        mid_rows = state[mid.id]["rows"]
        raw_rows = state[raw.id]["rows"]
        self.assertGreater(top_rows[2]["replenish_qty"], 0.0)
        # parent lead time 5 - days_to_prepare 2 = shift 3 days, clamped to today
        spans = top.company_id._get_date_range()
        mid_day = max(
            date.fromisoformat(top_rows[2]["date_start"]) - timedelta(days=3),
            fields.Date.context_today(top),
        )
        mid_index = next(
            idx for idx, (a, b) in enumerate(spans) if a <= mid_day <= b
        )
        self.assertAlmostEqual(
            mid_rows[mid_index]["indirect_demand_qty"],
            top_rows[2]["replenish_qty"] * 1.0,
            places=2,
        )
        raw_day = max(
            date.fromisoformat(mid_rows[mid_index]["date_start"]) - timedelta(days=2),
            fields.Date.context_today(top),
        )
        raw_index = next(
            idx for idx, (a, b) in enumerate(spans) if a <= raw_day <= b
        )
        # the safety target and the large period demand both reach the raw component
        self.assertGreaterEqual(raw_rows[raw_index]["indirect_demand_qty"], 80.0)
        self.assertAlmostEqual(
            raw_rows[raw_index]["indirect_demand_qty"],
            (mid_rows[0]["replenish_qty"] + mid_rows[mid_index]["replenish_qty"]) * 2.0
            if raw_index == 0
            else mid_rows[mid_index]["replenish_qty"] * 2.0,
            places=2,
        )

    def test_a2_batch_size_and_min_floor(self):
        top = self._make_schedule(forecast_target_qty=5.0, min_to_replenish_qty=12.0)
        self.top_bom.write({"enable_batch_size": True, "batch_size": 7.0})
        top.set_forecast_qty(1, 10.0)
        state = top.get_production_schedule_view_state()
        rows = state[top.id]["rows"]
        qty = rows[1]["replenish_qty"]
        self.assertAlmostEqual(qty, 12.0, places=2)
        top.write({"min_to_replenish_qty": 1.0})
        state = top.get_production_schedule_view_state()
        qty = state[top.id]["rows"][1]["replenish_qty"]
        self.assertAlmostEqual(qty, 14.0, places=2)
        self.assertAlmostEqual(qty % 7.0, 0.0, places=2)
        top.write({"forecast_target_qty": 10.0, "min_to_replenish_qty": 3.0})
        self.top_bom.write({"enable_batch_size": False})
        qty = top._get_replenish_qty(8.5)
        self.assertAlmostEqual(qty, 3.0, places=2)
        self.assertEqual(top._get_replenish_qty(50.0), 0.0)

    def test_a3_manual_overrides_and_reset(self):
        top = self._make_schedule()
        top.set_replenish_qty(0, 77.0)
        state = top.get_production_schedule_view_state()
        row = state[top.id]["rows"][0]
        self.assertTrue(row["replenish_qty_updated"])
        self.assertEqual(row["replenish_qty"], 77.0)
        top.remove_replenish_qty(0)
        state = top.get_production_schedule_view_state()
        row = state[top.id]["rows"][0]
        self.assertFalse(row["replenish_qty_updated"])
        self.assertNotEqual(row["replenish_qty"], 77.0)

    def test_a4_forecast_suggestion_validation_and_apply(self):
        top = self._make_schedule()
        with self.assertRaises(ValidationError):
            self.env["mrp.mps.forecast.suggestion"].create({
                "mrp_mps_ids": [(6, 0, [top.id])],
                "based_on": "actual_demand",
                "percent_factor": -10,
            })
        wizard = self.env["mrp.mps.forecast.suggestion"].create({
            "mrp_mps_ids": [(6, 0, [top.id])],
            "based_on": "30_days",
            "percent_factor": 100,
            "period": 1,
        })
        self.assertEqual(wizard.product_id, top.product_id)
        suggestion_model = self.env["mrp.mps.forecast.suggestion"]
        action = suggestion_model.action_open_suggest_forecasted_form_view([top.id])
        self.assertEqual(action["res_model"], "mrp.mps.forecast.suggestion")
        self.assertEqual(action["context"]["default_period"], 1)
        self.assertEqual(action["context"]["default_based_on"], "actual_demand")
        # plant a delivery in the current period and suggest from actual demand
        self.top_product.product_tmpl_id.type = "consu"
        picking_type = self.warehouse.out_type_id
        picking = self.env["stock.picking"].create({
            "picking_type_id": picking_type.id,
            "location_id": self.warehouse.lot_stock_id.id,
            "location_dest_id": self.env.ref("stock.stock_location_customers").id,
            "move_ids": [(0, 0, {
                "description_picking": self.top_product.name,
                "product_id": self.top_product.id,
                "product_uom_qty": 13.0,
                "uom_id": self.top_product.uom_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": self.env.ref("stock.stock_location_customers").id,
                "state": "done",
            })],
        })
        picking.move_ids.write({"state": "done", "quantity": 13.0, "picked": True})
        suggestion = self.env["mrp.mps.forecast.suggestion"].create({
            "mrp_mps_ids": [(6, 0, [top.id])],
            "based_on": "actual_demand",
            "percent_factor": 100,
            "period": 1,
        })
        quantities = suggestion._get_suggestion_quantities()
        self.assertAlmostEqual(quantities[0], 13.0, places=2)
        suggestion.apply_forecast_quantity_suggestion()
        state = top.get_production_schedule_view_state()
        self.assertAlmostEqual(state[top.id]["rows"][0]["forecast_qty"], 13.0, places=2)

    def test_a4_drilldowns(self):
        top = self._make_schedule()
        span = top.company_id._get_date_range()[0]
        start = fields.Date.to_string(span[0])
        stop = fields.Date.to_string(span[1])
        demand_action = top.action_open_actual_demand_details("Current", start, stop)
        self.assertEqual(demand_action["res_model"], "stock.picking")
        details = top.action_open_actual_replenishment_details("Current", start, stop)
        self.assertEqual(details["res_model"], "mrp.mps.forecast.details")
        wizard = self.env["mrp.mps.forecast.details"].browse(details["res_id"])
        self.assertIn("manufacture_string", wizard.read(["manufacture_string"])[0])

    def test_a10_rbac_and_multicompany(self):
        top = self._make_schedule()
        user = self.env["res.users"].create({
            "name": "MPS Plain User",
            "login": "mps_plain_user_rs",
            "company_id": self.company.id,
            "company_ids": [(6, 0, [self.company.id])],
            "group_ids": [(6, 0, [
                self.env.ref("base.group_user").id,
                self.env.ref("mrp.group_mrp_user").id,
            ])],
        })
        with self.assertRaises(AccessError):
            self.env["mrp.production.schedule"].with_user(user).search([])
        with self.assertRaises(AccessError):
            top.with_user(user).set_forecast_qty(0, 5.0)
        other_company = self.env["res.company"].create({"name": "MPS Other Co"})
        self.env["stock.warehouse"].create({
            "name": "Other WH",
            "code": "OWH",
            "company_id": other_company.id,
        })
        other_wh = self.env["stock.warehouse"].search(
            [("company_id", "=", other_company.id)], limit=1
        )
        other_product = self.make_product("RS-OTHER-01", "Other Co Product", 10.0, "buy")
        other = self.env["mrp.production.schedule"].sudo().create({
            "product_id": other_product.id,
            "warehouse_id": other_wh.id,
            "company_id": other_company.id,
        })
        visible = self.env["mrp.production.schedule"].with_user(self.manager).search([])
        self.assertNotIn(other.id, visible.ids)
        self.assertIn(top.id, visible.ids)

    def test_company_settings_and_period_guards(self):
        self.assertNotEqual(self.company.manufacturing_period, "day")
        with self.assertRaises(ValidationError):
            self.company.write({"manufacturing_period_to_display_month": 0})
        self.env.company.save_company_settings({
            "mrp_mps_show_actual_demand": True,
            "manufacturing_period": "week",
        })
        self.assertTrue(self.company.mrp_mps_show_actual_demand)
        self.assertEqual(self.company.manufacturing_period, "week")
        self.env.company.save_company_settings({
            "mrp_mps_show_actual_demand": False,
            "manufacturing_period": "month",
        })
        state = self.env["mrp.production.schedule"].get_mps_view_state()
        self.assertEqual(state["default_period"], "month")
        self.assertIn("groups", state)
        self.assertEqual(len(state["dates"]), self.company.manufacturing_period_to_display_month)



@tagged("post_install", "-at_install")
class TestMrpMpsReplenishment(TestMrpMpsBase):
    def _make_buy_schedule(self, **extra):
        vals = {
            "product_id": self.raw_product.id,
            "warehouse_id": self.warehouse.id,
            "company_id": self.company.id,
            "forecast_target_qty": 10.0,
        }
        vals.update(extra)
        return self.env["mrp.production.schedule"].with_user(self.manager).create(vals)

    def test_a3_manual_replenish_and_trigger_skip(self):
        raw = self._make_buy_schedule(replenish_trigger="manual")
        raw.set_forecast_qty(0, 20.0)
        raw.action_replenish(based_on_lead_time=False)
        rfqs = self.env["purchase.order"].search([("origin", "like", "MPS")])
        self.assertTrue(rfqs)
        raw_schedule = self.env["mrp.production.schedule"].search(
            [("product_id", "=", self.raw_product.id)]
        )
        state = raw_schedule.get_production_schedule_view_state()
        rows = state[raw.id]["rows"]
        self.assertTrue(rows[0]["launched"] or rows[0]["to_relaunch"])

    def test_a3_never_trigger_is_skipped(self):
        top = self._make_schedule(replenish_trigger="never")
        top.set_forecast_qty(0, 50.0)
        top.action_replenish(based_on_lead_time=True)
        mo_count = self.env["mrp.production"].search_count(
            [("product_id", "=", self.top_product.id)]
        )
        self.assertEqual(mo_count, 0)

    def test_a3_separate_period_rfqs_and_automated_cron(self):
        # product 2 bought raw item
        raw2 = self.make_product("RS-RAW-02", "Raw Aluminum Bar", 3.0, "buy")
        self.env["product.supplierinfo"].create({
            "partner_id": self.vendor.id,
            "product_tmpl_id": raw2.product_tmpl_id.id,
            "price": 3.0,
            "min_qty": 0.0,
            "delay": 1,
            "company_id": self.company.id,
        })
        schedule = self.env["mrp.production.schedule"].with_user(self.manager).create({
            "product_id": raw2.id,
            "warehouse_id": self.warehouse.id,
            "company_id": self.company.id,
            "forecast_target_qty": 0.0,
            "replenish_trigger": "automated",
        })
        # two periods inside the lead-time horizon with replenishment need
        schedule.set_forecast_qty(0, 5.0)
        schedule.set_forecast_qty(1, 7.0)
        schedule.action_cron_replenish()
        rfqs = self.env["purchase.order"].search([
            ("origin", "like", "MPS"),
            ("order_line.product_id", "=", raw2.id),
        ])
        self.assertTrue(rfqs)
        dates = {fields.Date.to_date(rfq.date_planned) for rfq in rfqs}
        self.assertEqual(len(dates), len(rfqs))
        # manual triggered schedules must not be touched by the cron
        before = self.env["purchase.order"].search_count([("origin", "like", "MPS")])
        raw = self._make_buy_schedule(replenish_trigger="manual")
        raw.set_forecast_qty(0, 30.0)
        schedule.action_cron_replenish()
        after = self.env["purchase.order"].search_count([("origin", "like", "MPS")])
        self.assertEqual(before, after)

    def test_a3_kit_procurement_skips_scheduled_component(self):
        kit_product = self.make_product("RS-KIT-01", "Desk Kit", 1.0, "manufacture")
        sched_comp = self.make_product("RS-KIT-COMP-A", "Kit Screws", 1.0, "buy")
        free_comp = self.make_product("RS-KIT-COMP-B", "Kit Brackets", 1.0, "buy")
        self.env["product.supplierinfo"].create({
            "partner_id": self.vendor.id,
            "product_tmpl_id": free_comp.product_tmpl_id.id,
            "price": 1.0,
            "min_qty": 0.0,
            "delay": 0,
            "company_id": self.company.id,
        })
        kit_bom = self.env["mrp.bom"].create({
            "product_tmpl_id": kit_product.product_tmpl_id.id,
            "product_qty": 1.0,
            "type": "phantom",
            "bom_line_ids": [
                (0, 0, {"product_id": sched_comp.id, "product_qty": 1.0}),
                (0, 0, {"product_id": free_comp.id, "product_qty": 2.0}),
            ],
        })
        # one component already present in MPS
        existing = self.env["mrp.production.schedule"].with_user(self.manager).create({
            "product_id": sched_comp.id,
            "warehouse_id": self.warehouse.id,
            "company_id": self.company.id,
        })
        self.assertTrue(existing)
        kit_schedule = self.env["mrp.production.schedule"].with_user(self.manager).create({
            "product_id": kit_product.id,
            "warehouse_id": self.warehouse.id,
            "company_id": self.company.id,
            "bom_id": kit_bom.id,
            "forecast_target_qty": 0.0,
            "replenish_trigger": "manual",
        })
        kit_schedule.set_forecast_qty(0, 5.0)
        kit_schedule.action_replenish(based_on_lead_time=False)
        rfqs = self.env["purchase.order"].search([("origin", "like", "MPS")])
        bought_products = rfqs.order_line.product_id
        self.assertIn(free_comp, bought_products)
        self.assertNotIn(sched_comp, bought_products)

    def test_a3_manufacture_order_created(self):
        top = self._make_schedule(forecast_target_qty=10.0)
        top.set_forecast_qty(0, 25.0)
        top.action_replenish(based_on_lead_time=False)
        mos = self.env["mrp.production"].search([("product_id", "=", self.top_product.id)])
        self.assertTrue(mos)
        self.assertIn("MPS", mos[0].origin or "")
