# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestMpsCommon(TransactionCase):  # mps
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)],
            limit=1,
        )
        cls.factory = cls.env['mrp.bom']
        cls.buy_route = cls.env.ref('purchase_stock.route_warehouse0_buy')
        cls.buy_route.product_selectable = True
        cls.manufacture_route = cls.env.ref('mrp.route_warehouse0_manufacture')
        cls.manufacture_route.product_selectable = True
        cls.vendor = cls.env['res.partner'].create({
            'name': 'MPS Components Vendor',
            'is_company': True,
        })
        cls.raw_product = cls.make_product(
            'RS-RAW-01', 'Raw Steel Plate', 5.0, 'buy'
        )
        cls.mid_product = cls.make_product(
            'RS-MID-01', 'Welded Frame', 20.0, 'manufacture'
        )
        cls.top_product = cls.make_product(
            'RS-TOP-01', 'Assembled Desk', 40.0, 'manufacture'
        )
        cls.env['product.supplierinfo'].create({
            'partner_id': cls.vendor.id,
            'product_tmpl_id': cls.raw_product.product_tmpl_id.id,
            'price': 2.0,
            'min_qty': 0.0,
            'delay': 2,
            'company_id': cls.company.id,
        })
        cls.mid_bom = cls.factory.create({
            'product_tmpl_id': cls.mid_product.product_tmpl_id.id,
            'product_qty': 1.0,
            'produce_delay': 3,
            'days_to_prepare_mo': 1,
            'bom_line_ids': [
                (0, 0, {
                    'product_id': cls.raw_product.id,
                    'product_qty': 2.0,
                }),
            ],
        })
        cls.top_bom = cls.factory.create({
            'product_tmpl_id': cls.top_product.product_tmpl_id.id,
            'product_qty': 1.0,
            'produce_delay': 5,
            'days_to_prepare_mo': 2,
            'bom_line_ids': [
                (0, 0, {
                    'product_id': cls.mid_product.id,
                    'product_qty': 1.0,
                }),
            ],
        })
        base_user = cls.env.ref('base.group_user').id
        mrp_manager = cls.env.ref('mrp.group_mrp_manager').id
        cls.manager = cls.env['res.users'].create({
            'name': 'MPS Manager',
            'login': 'mps_manager_rs',
            'company_id': cls.company.id,
            'company_ids': [(6, 0, [cls.company.id])],
            'group_ids': [(6, 0, [base_user, mrp_manager])],
        })

    @classmethod
    def make_product(cls, code, name, standard_price, route_action):
        product = cls.env['product.product'].create({
            'name': name,
            'default_code': code,
            'type': 'consu',
            'is_storable': True,
            'standard_price': standard_price,
            'uom_id': cls.env.ref('uom.product_uom_unit').id,
        })
        route = cls.buy_route if route_action == 'buy' else cls.manufacture_route
        product.write({'route_ids': [(6, 0, [route.id])]})
        return product

    def _schedule_model(self):
        return self.env['mrp.production.schedule'].with_user(self.manager)

    def _make_schedule(self, product=None, **extra):
        vals = {
            'product_id': (product or self.top_product).id,
            'warehouse_id': self.warehouse.id,
            'company_id': self.company.id,
            'forecast_target_qty': 10.0,
        }
        if product in (None, self.top_product):
            vals['bom_id'] = self.top_bom.id
        vals.update(extra)
        return self._schedule_model().create(vals)

    def _row_state(self, schedule, index=0):
        state = schedule.get_production_schedule_view_state()
        return state[schedule.id]['rows'][index]

    def _deliver(self, product, qty):
        customers = self.env.ref('stock.stock_location_customers')
        stock = self.warehouse.lot_stock_id
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': stock.id,
            'location_dest_id': customers.id,
            'move_ids': [
                (
                    0,
                    0,
                    {
                        'description_picking': product.name,
                        'product_id': product.id,
                        'product_uom_qty': qty,
                        'uom_id': product.uom_id.id,
                        'location_id': stock.id,
                        'location_dest_id': customers.id,
                    },
                ),
            ],
        })
        picking.move_ids.write({'state': 'done', 'quantity': qty, 'picked': True})
        return picking


@tagged('post_install', '-at_install')
class TestMpsBackend(TestMpsCommon):
    def test_a2_bom_explosion_and_sequence(self):
        top = self._make_schedule()
        wanted = [self.top_product.id, self.mid_product.id, self.raw_product.id]
        schedules = self._schedule_model().search([
            ('company_id', '=', self.company.id),
            ('product_id', 'in', wanted),
        ])
        by_product = {s.product_id.id: s for s in schedules}
        for pid in wanted:
            self.assertIn(pid, by_product)
        self.assertTrue(by_product[self.mid_product.id].is_indirect)
        self.assertTrue(by_product[self.raw_product.id].is_indirect)
        self.assertEqual(by_product[self.mid_product.id].bom_id, self.mid_bom)
        self.assertLess(
            top.mps_sequence,
            by_product[self.mid_product.id].mps_sequence,
        )
        self.assertLess(
            by_product[self.mid_product.id].mps_sequence,
            by_product[self.raw_product.id].mps_sequence,
        )
        reused = self._make_schedule()
        self.assertEqual(reused.id, top.id)

    def test_a2_starting_inventory_and_rollover(self):
        schedule = self._make_schedule(forecast_target_qty=15.0)
        state = schedule.get_production_schedule_view_state()
        self.assertIn(schedule.id, state)
        rows = state[schedule.id]['rows']
        months = self.company.manufacturing_period_to_display_month
        self.assertEqual(len(rows), months)
        schedule.set_forecast_qty(0, 20.0)
        schedule.set_forecast_qty(1, 30.0)
        state = schedule.get_production_schedule_view_state()
        rows = state[schedule.id]['rows']
        self.assertEqual(rows[0]['forecast_qty'], 20.0)
        self.assertEqual(rows[1]['forecast_qty'], 30.0)
        first_day = fields.Date.to_date(rows[0]['date_start'])
        start0 = schedule._get_inventory_at_start(first_day)
        self.assertAlmostEqual(
            rows[0]['starting_inventory_qty'], start0, places=2
        )
        expected = 15.0 - (start0 - 20.0)
        self.assertAlmostEqual(rows[0]['replenish_qty'], expected, places=2)
        self.assertAlmostEqual(
            rows[1]['starting_inventory_qty'],
            rows[0]['safety_stock_qty'],
            places=2,
        )
        self.assertGreater(rows[1]['starting_inventory_qty'], 0.0)

    def test_a2_indirect_demand_and_shift(self):
        top = self._make_schedule(forecast_target_qty=10.0)
        mid = self._schedule_model().search([
            ('product_id', '=', self.mid_product.id),
            ('warehouse_id', '=', self.warehouse.id),
        ], limit=1)
        raw = self._schedule_model().search([
            ('product_id', '=', self.raw_product.id),
            ('warehouse_id', '=', self.warehouse.id),
        ], limit=1)
        self.assertTrue(mid and raw)
        top.set_forecast_qty(2, 40.0)
        state = (top | mid | raw).get_production_schedule_view_state()
        top_rows = state[top.id]['rows']
        mid_rows = state[mid.id]['rows']
        raw_rows = state[raw.id]['rows']
        self.assertGreater(top_rows[2]['replenish_qty'], 0.0)
        spans = top.company_id._get_date_range()
        today = fields.Date.context_today(top)
        second_start = date.fromisoformat(top_rows[2]['date_start'])
        mid_day = max(second_start - timedelta(days=3), today)
        mid_index = next(
            idx for idx, (a, b) in enumerate(spans) if a <= mid_day <= b
        )
        self.assertAlmostEqual(
            mid_rows[mid_index]['indirect_demand_qty'],
            top_rows[2]['replenish_qty'] * 1.0,
            places=2,
        )
        mid_start = date.fromisoformat(mid_rows[mid_index]['date_start'])
        raw_day = max(mid_start - timedelta(days=2), today)
        raw_index = next(
            idx for idx, (a, b) in enumerate(spans) if a <= raw_day <= b
        )
        self.assertGreaterEqual(
            raw_rows[raw_index]['indirect_demand_qty'], 80.0
        )
        if raw_index == 0:
            expected = (
                mid_rows[0]['replenish_qty']
                + mid_rows[mid_index]['replenish_qty']
            ) * 2.0
        else:
            expected = mid_rows[mid_index]['replenish_qty'] * 2.0
        self.assertAlmostEqual(
            raw_rows[raw_index]['indirect_demand_qty'], expected, places=2
        )

    def test_a2_batch_size_and_min_floor(self):
        top = self._make_schedule(
            forecast_target_qty=5.0, min_to_replenish_qty=12.0
        )
        self.top_bom.write({'enable_batch_size': True, 'batch_size': 7.0})
        top.set_forecast_qty(1, 10.0)
        row = self._row_state(top, 1)
        self.assertAlmostEqual(row['replenish_qty'], 12.0, places=2)
        top.write({'min_to_replenish_qty': 1.0})
        row = self._row_state(top, 1)
        self.assertAlmostEqual(row['replenish_qty'], 14.0, places=2)
        self.assertAlmostEqual(row['replenish_qty'] % 7.0, 0.0, places=2)
        top.write({'forecast_target_qty': 10.0, 'min_to_replenish_qty': 3.0})
        self.top_bom.write({'enable_batch_size': False})
        self.assertAlmostEqual(top._get_replenish_qty(8.5), 3.0, places=2)
        self.assertEqual(top._get_replenish_qty(50.0), 0.0)

    def test_a3_manual_overrides_and_reset(self):
        top = self._make_schedule()
        top.set_replenish_qty(0, 77.0)
        row = self._row_state(top, 0)
        self.assertTrue(row['replenish_qty_updated'])
        self.assertEqual(row['replenish_qty'], 77.0)
        top.remove_replenish_qty(0)
        row = self._row_state(top, 0)
        self.assertFalse(row['replenish_qty_updated'])
        self.assertNotEqual(row['replenish_qty'], 77.0)

    def test_a4_forecast_suggestion_validation_and_apply(self):
        top = self._make_schedule()
        wizard_model = self.env['mrp.mps.forecast.suggestion']
        with self.assertRaises(ValidationError):
            wizard_model.create({
                'mrp_mps_ids': [(6, 0, [top.id])],
                'based_on': 'actual_demand',
                'percent_factor': -10,
            })
        wizard = wizard_model.create({
            'mrp_mps_ids': [(6, 0, [top.id])],
            'based_on': '30_days',
            'percent_factor': 100,
            'period': 1,
        })
        self.assertEqual(wizard.product_id, top.product_id)
        action = wizard_model.action_open_suggest_forecasted_form_view([top.id])
        self.assertEqual(action['res_model'], 'mrp.mps.forecast.suggestion')
        self.assertEqual(action['context']['default_period'], 1)
        self.assertEqual(action['context']['default_based_on'], 'actual_demand')
        self.top_product.product_tmpl_id.type = 'consu'
        self._deliver(self.top_product, 13.0)
        suggestion = wizard_model.create({
            'mrp_mps_ids': [(6, 0, [top.id])],
            'based_on': 'actual_demand',
            'percent_factor': 100,
            'period': 1,
        })
        quantities = suggestion._get_suggestion_quantities()
        self.assertAlmostEqual(quantities[0], 13.0, places=2)
        suggestion.apply_forecast_quantity_suggestion()
        row = self._row_state(top, 0)
        self.assertAlmostEqual(row['forecast_qty'], 13.0, places=2)
        self.assertIn('Jan', suggestion.period_choices_json)

    def test_a4_bulk_suggestion_uses_each_schedule_demand(self):
        prod_a = self.make_product('RS-BULK-A', 'Bulk Alpha', 2.0, 'buy')
        prod_b = self.make_product('RS-BULK-B', 'Bulk Beta', 3.0, 'buy')
        sched_a = self._make_schedule(product=prod_a)
        sched_b = self._make_schedule(product=prod_b)
        self._deliver(prod_a, 13.0)
        self._deliver(prod_b, 4.0)
        wizard = self.env['mrp.mps.forecast.suggestion'].create({
            'mrp_mps_ids': [(6, 0, [sched_a.id, sched_b.id])],
            'based_on': 'actual_demand',
            'percent_factor': 100,
            'period': 1,
        })
        wizard.apply_forecast_quantity_suggestion()
        state = (sched_a | sched_b).get_production_schedule_view_state()
        self.assertAlmostEqual(
            state[sched_a.id]['rows'][0]['forecast_qty'], 13.0, places=2
        )
        self.assertAlmostEqual(
            state[sched_b.id]['rows'][0]['forecast_qty'], 4.0, places=2
        )

    def test_a4_drilldowns(self):
        top = self._make_schedule()
        span = top.company_id._get_date_range()[0]
        start = fields.Date.to_string(span[0])
        stop = fields.Date.to_string(span[1])
        demand_action = top.action_open_actual_demand_details(
            'Current', start, stop
        )
        self.assertEqual(demand_action['res_model'], 'stock.picking')
        details = top.action_open_actual_replenishment_details(
            'Current', start, stop
        )
        self.assertEqual(details['res_model'], 'mrp.mps.forecast.details')
        wizard = self.env['mrp.mps.forecast.details'].browse(details['res_id'])
        labels = wizard.read(['manufacture_string'])[0]
        self.assertIn('manufacture_string', labels)

    def test_a10_rbac_and_multicompany(self):
        top = self._make_schedule()
        base_user = self.env.ref('base.group_user').id
        mrp_user = self.env.ref('mrp.group_mrp_user').id
        user = self.env['res.users'].create({
            'name': 'MPS Plain User',
            'login': 'mps_plain_user_rs',
            'company_id': self.company.id,
            'company_ids': [(6, 0, [self.company.id])],
            'group_ids': [(6, 0, [base_user, mrp_user])],
        })
        with self.assertRaises(AccessError):
            self.env['mrp.production.schedule'].with_user(user).search([])
        with self.assertRaises(AccessError):
            top.with_user(user).set_forecast_qty(0, 5.0)
        other_company = self.env['res.company'].create({'name': 'MPS Other Co'})
        self.env['stock.warehouse'].create({
            'name': 'Other WH',
            'code': 'OWH',
            'company_id': other_company.id,
        })
        other_wh = self.env['stock.warehouse'].search(
            [('company_id', '=', other_company.id)],
            limit=1,
        )
        other_product = self.make_product(
            'RS-OTHER-01', 'Other Co Product', 10.0, 'buy'
        )
        other = self.env['mrp.production.schedule'].sudo().create({
            'product_id': other_product.id,
            'warehouse_id': other_wh.id,
            'company_id': other_company.id,
        })
        visible = self._schedule_model().search([])
        self.assertNotIn(other.id, visible.ids)
        self.assertIn(top.id, visible.ids)

    def test_company_settings_and_period_guards(self):
        self.assertNotEqual(self.company.manufacturing_period, 'day')
        with self.assertRaises(ValidationError):
            self.company.write({'manufacturing_period_to_display_month': 0})
        self.env['res.company'].save_company_settings({
            'mrp_mps_show_actual_demand': True,
            'manufacturing_period': 'week',
        })
        self.assertTrue(self.company.mrp_mps_show_actual_demand)
        self.assertEqual(self.company.manufacturing_period, 'week')
        self.env['res.company'].save_company_settings({
            'mrp_mps_show_actual_demand': False,
            'manufacturing_period': 'month',
        })
        state = self.env['mrp.production.schedule'].get_mps_view_state()
        self.assertEqual(state['default_period'], 'month')
        self.assertIn('groups', state)
        months = self.company.manufacturing_period_to_display_month
        self.assertEqual(len(state['dates']), months)

    def test_a10_manager_row_toggles_and_guard(self):
        self.company.write({'mrp_mps_show_actual_demand': False})
        base_user = self.env.ref('base.group_user').id
        mrp_user = self.env.ref('mrp.group_mrp_user').id
        plain = self.env['res.users'].create({
            'name': 'MPS Non Manager',
            'login': 'mps_non_manager_rs',
            'company_id': self.company.id,
            'company_ids': [(6, 0, [self.company.id])],
            'group_ids': [(6, 0, [base_user, mrp_user])],
        })
        manager_company = self.env['res.company'].with_user(self.manager)
        plain_company = self.env['res.company'].with_user(plain)
        with self.assertRaises(AccessError):
            plain_company.save_company_settings({
                'mrp_mps_show_actual_demand': True,
            })
        manager_company.save_company_settings({
            'mrp_mps_show_actual_demand': True,
            'mrp_mps_show_unknown_flag': True,
        })
        self.assertTrue(self.company.mrp_mps_show_actual_demand)
        self.assertFalse(hasattr(self.company, 'mrp_mps_show_unknown_flag'))
        manager_company.save_company_settings({
            'mrp_mps_show_actual_demand': False,
        })
        self.assertFalse(self.company.mrp_mps_show_actual_demand)

    def test_warehouse_default_callable(self):
        field = self.env['mrp.production.schedule']._fields['warehouse_id']
        self.assertTrue(callable(field.default))
        defaults = self.env['mrp.production.schedule'].default_get([
            'warehouse_id'
        ])
        self.assertEqual(defaults.get('warehouse_id'), self.warehouse.id)


@tagged('post_install', '-at_install')
class TestMpsReplenishment(TestMpsCommon):
    def _make_buy_schedule(self, **extra):
        vals = {
            'product_id': self.raw_product.id,
            'warehouse_id': self.warehouse.id,
            'company_id': self.company.id,
            'forecast_target_qty': 10.0,
        }
        vals.update(extra)
        return self._schedule_model().create(vals)

    def test_a3_manual_replenish_and_trigger_skip(self):
        raw = self._make_buy_schedule(replenish_trigger='manual')
        raw.set_forecast_qty(0, 20.0)
        raw.action_replenish(based_on_lead_time=False)
        rfqs = self.env['purchase.order'].search([('origin', 'like', 'MPS')])
        self.assertTrue(rfqs)
        raw_schedule = self.env['mrp.production.schedule'].search(
            [('product_id', '=', self.raw_product.id)]
        )
        state = raw_schedule.get_production_schedule_view_state()
        rows = state[raw.id]['rows']
        self.assertTrue(rows[0]['launched'] or rows[0]['to_relaunch'])

    def test_a3_never_trigger_is_skipped(self):
        top = self._make_schedule(replenish_trigger='never')
        top.set_forecast_qty(0, 50.0)
        top.action_replenish(based_on_lead_time=True)
        mo_count = self.env['mrp.production'].search_count(
            [('product_id', '=', self.top_product.id)]
        )
        self.assertEqual(mo_count, 0)

    def test_a3_separate_period_rfqs_and_automated_cron(self):
        raw2 = self.make_product('RS-RAW-02', 'Raw Aluminum Bar', 3.0, 'buy')
        self.env['product.supplierinfo'].create({
            'partner_id': self.vendor.id,
            'product_tmpl_id': raw2.product_tmpl_id.id,
            'price': 3.0,
            'min_qty': 0.0,
            'delay': 1,
            'company_id': self.company.id,
        })
        schedule = self._schedule_model().create({
            'product_id': raw2.id,
            'warehouse_id': self.warehouse.id,
            'company_id': self.company.id,
            'forecast_target_qty': 0.0,
            'replenish_trigger': 'automated',
        })
        schedule.set_forecast_qty(0, 5.0)
        schedule.set_forecast_qty(1, 7.0)
        schedule.action_cron_replenish()
        rfqs = self.env['purchase.order'].search([
            ('origin', 'like', 'MPS'),
            ('order_line.product_id', '=', raw2.id),
        ])
        self.assertTrue(rfqs)
        planned_days = {fields.Date.to_date(rfq.date_planned) for rfq in rfqs}
        self.assertEqual(len(planned_days), len(rfqs))
        before = self.env['purchase.order'].search_count([
            ('origin', 'like', 'MPS')
        ])
        raw = self._make_buy_schedule(replenish_trigger='manual')
        raw.set_forecast_qty(0, 30.0)
        schedule.action_cron_replenish()
        after = self.env['purchase.order'].search_count([
            ('origin', 'like', 'MPS')
        ])
        self.assertEqual(before, after)

    def test_a3_kit_procurement_skips_scheduled_component(self):
        kit_product = self.make_product(
            'RS-KIT-01', 'Desk Kit', 1.0, 'manufacture'
        )
        sched_comp = self.make_product(
            'RS-KIT-COMP-A', 'Kit Screws', 1.0, 'buy'
        )
        free_comp = self.make_product(
            'RS-KIT-COMP-B', 'Kit Brackets', 1.0, 'buy'
        )
        self.env['product.supplierinfo'].create({
            'partner_id': self.vendor.id,
            'product_tmpl_id': free_comp.product_tmpl_id.id,
            'price': 1.0,
            'min_qty': 0.0,
            'delay': 0,
            'company_id': self.company.id,
        })
        kit_bom = self.env['mrp.bom'].create({
            'product_tmpl_id': kit_product.product_tmpl_id.id,
            'product_qty': 1.0,
            'type': 'phantom',
            'bom_line_ids': [
                (0, 0, {'product_id': sched_comp.id, 'product_qty': 1.0}),
                (0, 0, {'product_id': free_comp.id, 'product_qty': 2.0}),
            ],
        })
        existing = self._schedule_model().create({
            'product_id': sched_comp.id,
            'warehouse_id': self.warehouse.id,
            'company_id': self.company.id,
        })
        self.assertTrue(existing)
        kit_schedule = self._schedule_model().create({
            'product_id': kit_product.id,
            'warehouse_id': self.warehouse.id,
            'company_id': self.company.id,
            'bom_id': kit_bom.id,
            'forecast_target_qty': 0.0,
            'replenish_trigger': 'manual',
        })
        kit_schedule.set_forecast_qty(0, 5.0)
        kit_schedule.action_replenish(based_on_lead_time=False)
        rfqs = self.env['purchase.order'].search([('origin', 'like', 'MPS')])
        bought = rfqs.order_line.product_id
        self.assertIn(free_comp, bought)
        self.assertNotIn(sched_comp, bought)

    def test_a3_manufacture_order_created(self):
        top = self._make_schedule(forecast_target_qty=10.0)
        top.set_forecast_qty(0, 25.0)
        top.action_replenish(based_on_lead_time=False)
        mos = self.env['mrp.production'].search(
            [('product_id', '=', self.top_product.id)]
        )
        self.assertTrue(mos)
        self.assertIn('MPS', mos[0].origin or '')