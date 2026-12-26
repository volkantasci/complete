# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, datetime, timedelta  # mps-clean
from unittest import mock  # mps-clean

from odoo import fields
from odoo.exceptions import AccessError, ValidationError  # mps-clean
from odoo.tests import TransactionCase, tagged  # mps-clean


@tagged('post_install', '-at_install')
class TestMpsCommon(TransactionCase):  # mps
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company  # mps-clean
        cls.warehouse = cls.env['stock.warehouse'].search(  # mps-clean
            [('company_id', '=', cls.company.id)],  # mps-clean
            limit=1,
        )
        cls.factory = cls.env['mrp.bom']  # mps-clean
        cls.buy_route = cls.env.ref('purchase_stock.route_warehouse0_buy')  # mps-clean
        cls.buy_route.product_selectable = True  # mps-clean
        cls.manufacture_route = cls.env.ref('mrp.route_warehouse0_manufacture')  # mps-clean
        cls.manufacture_route.product_selectable = True  # mps-clean
        cls.vendor = cls.env['res.partner'].create({  # mps-clean
            'name': 'MPS Components Vendor',  # mps-clean
            'is_company': True,
        })
        cls.raw_product = cls.make_product(  # mps-clean
            'RS-RAW-01', 'Raw Steel Plate', 5.0, 'buy'  # mps-clean
        )
        cls.mid_product = cls.make_product(  # mps-clean
            'RS-MID-01', 'Welded Frame', 20.0, 'manufacture'  # mps-clean
        )
        cls.top_product = cls.make_product(  # mps-clean
            'RS-TOP-01', 'Assembled Desk', 40.0, 'manufacture'  # mps-clean
        )
        cls.env['product.supplierinfo'].create({  # mps-clean
            'partner_id': cls.vendor.id,  # mps-clean
            'product_tmpl_id': cls.raw_product.product_tmpl_id.id,  # mps-clean
            'price': 2.0,
            'min_qty': 0.0,
            'delay': 2,
            'company_id': cls.company.id,  # mps-clean
        })
        cls.mid_bom = cls.factory.create({  # mps-clean
            'product_tmpl_id': cls.mid_product.product_tmpl_id.id,  # mps-clean
            'product_qty': 1.0,
            'produce_delay': 3,
            'days_to_prepare_mo': 1,
            'bom_line_ids': [
                (0, 0, {
                    'product_id': cls.raw_product.id,  # mps-clean
                    'product_qty': 2.0,
                }),
            ],
        })
        cls.top_bom = cls.factory.create({  # mps-clean
            'product_tmpl_id': cls.top_product.product_tmpl_id.id,  # mps-clean
            'product_qty': 1.0,
            'produce_delay': 5,
            'days_to_prepare_mo': 2,
            'bom_line_ids': [
                (0, 0, {
                    'product_id': cls.mid_product.id,  # mps-clean
                    'product_qty': 1.0,
                }),
            ],
        })
        base_user = cls.env.ref('base.group_user').id  # mps-clean
        mrp_manager = cls.env.ref('mrp.group_mrp_manager').id  # mps-clean
        cls.manager = cls.env['res.users'].create({  # mps-clean
            'name': 'MPS Manager',
            'login': 'mps_manager_rs',  # mps-clean
            'company_id': cls.company.id,  # mps-clean
            'company_ids': [(6, 0, [cls.company.id])],  # mps-clean
            'group_ids': [(6, 0, [base_user, mrp_manager])],  # mps-clean
        })

    @classmethod
    def make_product(cls, code, name, standard_price, route_action):  # mps-clean
        product = cls.env['product.product'].create({  # mps-clean
            'name': name,
            'default_code': code,
            'type': 'consu',
            'is_storable': True,
            'standard_price': standard_price,  # mps-clean
            'uom_id': cls.env.ref('uom.product_uom_unit').id,  # mps-clean
        })
        route = cls.buy_route if route_action == 'buy' else cls.manufacture_route  # mps-clean
        product.write({'route_ids': [(6, 0, [route.id])]})  # mps-clean
        return product

    def _schedule_model(self):  # mps-clean
        return self.env['mrp.production.schedule'].with_user(self.manager)  # mps-clean

    def _make_schedule(self, product=None, **extra):  # mps-clean
        vals = {
            'product_id': (product or self.top_product).id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'forecast_target_qty': 10.0,  # mps-clean
        }
        if product in (None, self.top_product):  # mps-clean
            vals['bom_id'] = self.top_bom.id  # mps-clean
        vals.update(extra)
        return self._schedule_model().create(vals)  # mps-clean

    def _row_state(self, schedule, index=0):  # mps-clean
        state = schedule.get_production_schedule_view_state()  # mps-clean
        return state[schedule.id]['rows'][index]  # mps-clean

    def _deliver(self, product, qty):  # mps-clean
        customers = self.env.ref('stock.stock_location_customers')  # mps-clean
        stock = self.warehouse.lot_stock_id  # mps-clean
        picking = self.env['stock.picking'].create({  # mps-clean
            'picking_type_id': self.warehouse.out_type_id.id,  # mps-clean
            'location_id': stock.id,
            'location_dest_id': customers.id,  # mps-clean
            'move_ids': [
                (
                    0,
                    0,
                    {
                        'description_picking': product.name,  # mps-clean
                        'product_id': product.id,
                        'product_uom_qty': qty,
                        'uom_id': product.uom_id.id,  # mps-clean
                        'location_id': stock.id,
                        'location_dest_id': customers.id,  # mps-clean
                    },
                ),
            ],
        })
        picking.move_ids.write({'state': 'done', 'quantity': qty, 'picked': True})  # mps-clean
        return picking


@tagged('post_install', '-at_install')
class TestMpsBackend(TestMpsCommon):  # mps-clean
    def test_a2_bom_explosion_and_sequence(self):  # mps-clean
        top = self._make_schedule()  # mps-clean
        wanted = [self.top_product.id, self.mid_product.id, self.raw_product.id]  # mps-clean
        schedules = self._schedule_model().search([  # mps-clean
            ('company_id', '=', self.company.id),  # mps-clean
            ('product_id', 'in', wanted),  # mps-clean
        ])
        by_product = {s.product_id.id: s for s in schedules}  # mps-clean
        for pid in wanted:
            self.assertIn(pid, by_product)  # mps-clean
        self.assertTrue(by_product[self.mid_product.id].is_indirect)  # mps-clean
        self.assertTrue(by_product[self.raw_product.id].is_indirect)  # mps-clean
        self.assertEqual(by_product[self.mid_product.id].bom_id, self.mid_bom)  # mps-clean
        self.assertLess(
            top.mps_sequence,
            by_product[self.mid_product.id].mps_sequence,  # mps-clean
        )
        self.assertLess(
            by_product[self.mid_product.id].mps_sequence,  # mps-clean
            by_product[self.raw_product.id].mps_sequence,  # mps-clean
        )
        reused = self._make_schedule()  # mps-clean
        self.assertEqual(reused.id, top.id)  # mps-clean

    def test_a2_starting_inventory_and_rollover(self):  # mps-clean
        schedule = self._make_schedule(forecast_target_qty=15.0)  # mps-clean
        state = schedule.get_production_schedule_view_state()  # mps-clean
        self.assertIn(schedule.id, state)  # mps-clean
        rows = state[schedule.id]['rows']  # mps-clean
        months = self.company.manufacturing_period_to_display_month  # mps-clean
        self.assertEqual(len(rows), months)  # mps-clean
        schedule.set_forecast_qty(0, 20.0)  # mps-clean
        schedule.set_forecast_qty(1, 30.0)  # mps-clean
        state = schedule.get_production_schedule_view_state()  # mps-clean
        rows = state[schedule.id]['rows']  # mps-clean
        self.assertEqual(rows[0]['forecast_qty'], 20.0)  # mps-clean
        self.assertEqual(rows[1]['forecast_qty'], 30.0)  # mps-clean
        first_day = fields.Date.to_date(rows[0]['date_start'])  # mps-clean
        start0 = schedule._get_inventory_at_start(first_day)  # mps-clean
        self.assertAlmostEqual(
            rows[0]['starting_inventory_qty'], start0, places=2  # mps-clean
        )
        expected = 15.0 - (start0 - 20.0)  # mps-clean
        self.assertAlmostEqual(rows[0]['replenish_qty'], expected, places=2)  # mps-clean
        self.assertAlmostEqual(
            rows[1]['starting_inventory_qty'],  # mps-clean
            rows[0]['safety_stock_qty'],  # mps-clean
            places=2,
        )
        self.assertGreater(rows[1]['starting_inventory_qty'], 0.0)  # mps-clean

    def test_a2_indirect_demand_and_shift(self):  # mps-clean
        top = self._make_schedule(forecast_target_qty=10.0)  # mps-clean
        mid = self._schedule_model().search([  # mps-clean
            ('product_id', '=', self.mid_product.id),  # mps-clean
            ('warehouse_id', '=', self.warehouse.id),  # mps-clean
        ], limit=1)
        raw = self._schedule_model().search([  # mps-clean
            ('product_id', '=', self.raw_product.id),  # mps-clean
            ('warehouse_id', '=', self.warehouse.id),  # mps-clean
        ], limit=1)
        self.assertTrue(mid and raw)  # mps-clean
        top.set_forecast_qty(2, 40.0)  # mps-clean
        state = (top | mid | raw).get_production_schedule_view_state()  # mps-clean
        top_rows = state[top.id]['rows']  # mps-clean
        mid_rows = state[mid.id]['rows']  # mps-clean
        raw_rows = state[raw.id]['rows']  # mps-clean
        self.assertGreater(top_rows[2]['replenish_qty'], 0.0)  # mps-clean
        spans = top.company_id._get_date_range()  # mps-clean
        today = fields.Date.context_today(top)  # mps-clean
        second_start = date.fromisoformat(top_rows[2]['date_start'])  # mps-clean
        mid_day = max(second_start - timedelta(days=3), today)  # mps-clean
        mid_index = next(
            idx for idx, (a, b) in enumerate(spans) if a <= mid_day <= b  # mps-clean
        )
        self.assertAlmostEqual(
            mid_rows[mid_index]['indirect_demand_qty'],  # mps-clean
            top_rows[2]['replenish_qty'] * 1.0,  # mps-clean
            places=2,
        )
        mid_start = date.fromisoformat(mid_rows[mid_index]['date_start'])  # mps-clean
        raw_day = max(mid_start - timedelta(days=2), today)  # mps-clean
        raw_index = next(
            idx for idx, (a, b) in enumerate(spans) if a <= raw_day <= b  # mps-clean
        )
        self.assertGreaterEqual(
            raw_rows[raw_index]['indirect_demand_qty'], 80.0  # mps-clean
        )
        if raw_index == 0:
            expected = (
                mid_rows[0]['replenish_qty']  # mps-clean
                + mid_rows[mid_index]['replenish_qty']  # mps-clean
            ) * 2.0
        else:
            expected = mid_rows[mid_index]['replenish_qty'] * 2.0  # mps-clean
        self.assertAlmostEqual(
            raw_rows[raw_index]['indirect_demand_qty'], expected, places=2  # mps-clean
        )

    def test_a2_batch_size_and_min_floor(self):  # mps-clean
        top = self._make_schedule(  # mps-clean
            forecast_target_qty=5.0, min_to_replenish_qty=12.0  # mps-clean
        )
        self.top_bom.write({'enable_batch_size': True, 'batch_size': 7.0})  # mps-clean
        top.set_forecast_qty(1, 10.0)  # mps-clean
        row = self._row_state(top, 1)  # mps-clean
        self.assertAlmostEqual(row['replenish_qty'], 12.0, places=2)  # mps-clean
        top.write({'min_to_replenish_qty': 1.0})  # mps-clean
        row = self._row_state(top, 1)  # mps-clean
        self.assertAlmostEqual(row['replenish_qty'], 14.0, places=2)  # mps-clean
        self.assertAlmostEqual(row['replenish_qty'] % 7.0, 0.0, places=2)  # mps-clean
        top.write({'forecast_target_qty': 10.0, 'min_to_replenish_qty': 3.0})  # mps-clean
        self.top_bom.write({'enable_batch_size': False})  # mps-clean
        self.assertAlmostEqual(top._get_replenish_qty(8.5), 3.0, places=2)  # mps-clean
        self.assertEqual(top._get_replenish_qty(50.0), 0.0)  # mps-clean

    def test_a3_manual_overrides_and_reset(self):  # mps-clean
        top = self._make_schedule()  # mps-clean
        top.set_replenish_qty(0, 77.0)  # mps-clean
        row = self._row_state(top, 0)  # mps-clean
        self.assertTrue(row['replenish_qty_updated'])  # mps-clean
        self.assertEqual(row['replenish_qty'], 77.0)  # mps-clean
        top.remove_replenish_qty(0)  # mps-clean
        row = self._row_state(top, 0)  # mps-clean
        self.assertFalse(row['replenish_qty_updated'])  # mps-clean
        self.assertNotEqual(row['replenish_qty'], 77.0)  # mps-clean

    def test_a4_forecast_suggestion_validation_and_apply(self):  # mps-clean
        top = self._make_schedule()  # mps-clean
        wizard_model = self.env['mrp.mps.forecast.suggestion']  # mps-clean
        with self.assertRaises(ValidationError):  # mps-clean
            wizard_model.create({
                'mrp_mps_ids': [(6, 0, [top.id])],  # mps-clean
                'based_on': 'actual_demand',  # mps-clean
                'percent_factor': -10,
            })
        wizard = wizard_model.create({  # mps-clean
            'mrp_mps_ids': [(6, 0, [top.id])],  # mps-clean
            'based_on': '30_days',
            'percent_factor': 100,
            'period': 1,
        })
        self.assertEqual(wizard.product_id, top.product_id)  # mps-clean
        action = wizard_model.action_open_suggest_forecasted_form_view([top.id])  # mps-clean
        self.assertEqual(action['res_model'], 'mrp.mps.forecast.suggestion')  # mps-clean
        self.assertEqual(action['context']['default_period'], 1)  # mps-clean
        self.assertEqual(action['context']['default_based_on'], 'actual_demand')  # mps-clean
        self.top_product.product_tmpl_id.type = 'consu'  # mps-clean
        self._deliver(self.top_product, 13.0)  # mps-clean
        suggestion = wizard_model.create({  # mps-clean
            'mrp_mps_ids': [(6, 0, [top.id])],  # mps-clean
            'based_on': 'actual_demand',  # mps-clean
            'percent_factor': 100,
            'period': 1,
        })
        quantities = suggestion._get_suggestion_quantities()  # mps-clean
        self.assertAlmostEqual(quantities[0], 13.0, places=2)  # mps-clean
        suggestion.apply_forecast_quantity_suggestion()  # mps-clean
        row = self._row_state(top, 0)  # mps-clean
        self.assertAlmostEqual(row['forecast_qty'], 13.0, places=2)  # mps-clean
        self.assertIn('Jan', suggestion.period_choices_json)  # mps-clean

    def test_a4_bulk_suggestion_uses_each_schedule_demand(self):  # mps-clean
        prod_a = self.make_product('RS-BULK-A', 'Bulk Alpha', 2.0, 'buy')  # mps-clean
        prod_b = self.make_product('RS-BULK-B', 'Bulk Beta', 3.0, 'buy')  # mps-clean
        sched_a = self._make_schedule(product=prod_a)  # mps-clean
        sched_b = self._make_schedule(product=prod_b)  # mps-clean
        self._deliver(prod_a, 13.0)  # mps-clean
        self._deliver(prod_b, 4.0)  # mps-clean
        wizard = self.env['mrp.mps.forecast.suggestion'].create({  # mps-clean
            'mrp_mps_ids': [(6, 0, [sched_a.id, sched_b.id])],  # mps-clean
            'based_on': 'actual_demand',  # mps-clean
            'percent_factor': 100,
            'period': 1,
        })
        wizard.apply_forecast_quantity_suggestion()  # mps-clean
        state = (sched_a | sched_b).get_production_schedule_view_state()  # mps-clean
        self.assertAlmostEqual(
            state[sched_a.id]['rows'][0]['forecast_qty'], 13.0, places=2  # mps-clean
        )
        self.assertAlmostEqual(
            state[sched_b.id]['rows'][0]['forecast_qty'], 4.0, places=2  # mps-clean
        )

    def test_a4_drilldowns(self):  # mps-clean
        top = self._make_schedule()  # mps-clean
        span = top.company_id._get_date_range()[0]  # mps-clean
        start = fields.Date.to_string(span[0])  # mps-clean
        stop = fields.Date.to_string(span[1])  # mps-clean
        demand_action = top.action_open_actual_demand_details(  # mps-clean
            'Current', start, stop
        )
        self.assertEqual(demand_action['res_model'], 'stock.picking')  # mps-clean
        details = top.action_open_actual_replenishment_details(  # mps-clean
            'Current', start, stop
        )
        self.assertEqual(details['res_model'], 'mrp.mps.forecast.details')  # mps-clean
        wizard = self.env['mrp.mps.forecast.details'].browse(details['res_id'])  # mps-clean
        labels = wizard.read(['manufacture_string'])[0]  # mps-clean
        self.assertIn('manufacture_string', labels)  # mps-clean

    def test_a10_rbac_and_multicompany(self):  # mps-clean
        top = self._make_schedule()  # mps-clean
        base_user = self.env.ref('base.group_user').id  # mps-clean
        mrp_user = self.env.ref('mrp.group_mrp_user').id  # mps-clean
        user = self.env['res.users'].create({  # mps-clean
            'name': 'MPS Plain User',
            'login': 'mps_plain_user_rs',  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'company_ids': [(6, 0, [self.company.id])],  # mps-clean
            'group_ids': [(6, 0, [base_user, mrp_user])],  # mps-clean
        })
        with self.assertRaises(AccessError):  # mps-clean
            self.env['mrp.production.schedule'].with_user(user).search([])  # mps-clean
        with self.assertRaises(AccessError):  # mps-clean
            top.with_user(user).set_forecast_qty(0, 5.0)  # mps-clean
        other_company = self.env['res.company'].create({'name': 'MPS Other Co'})  # mps-clean
        self.env['stock.warehouse'].create({  # mps-clean
            'name': 'Other WH',
            'code': 'OWH',
            'company_id': other_company.id,  # mps-clean
        })
        other_wh = self.env['stock.warehouse'].search(  # mps-clean
            [('company_id', '=', other_company.id)],  # mps-clean
            limit=1,
        )
        other_product = self.make_product(  # mps-clean
            'RS-OTHER-01', 'Other Co Product', 10.0, 'buy'  # mps-clean
        )
        other = self.env['mrp.production.schedule'].sudo().create({  # mps-clean
            'product_id': other_product.id,  # mps-clean
            'warehouse_id': other_wh.id,  # mps-clean
            'company_id': other_company.id,  # mps-clean
        })
        visible = self._schedule_model().search([])  # mps-clean
        self.assertNotIn(other.id, visible.ids)  # mps-clean
        self.assertIn(top.id, visible.ids)  # mps-clean

    def test_company_settings_and_period_guards(self):  # mps-clean
        self.assertNotEqual(self.company.manufacturing_period, 'day')  # mps-clean
        with self.assertRaises(ValidationError):  # mps-clean
            self.company.write({'manufacturing_period_to_display_month': 0})  # mps-clean
        self.env['res.company'].save_company_settings({  # mps-clean
            'mrp_mps_show_actual_demand': True,  # mps-clean
            'manufacturing_period': 'week',  # mps-clean
        })
        self.assertTrue(self.company.mrp_mps_show_actual_demand)  # mps-clean
        self.assertEqual(self.company.manufacturing_period, 'week')  # mps-clean
        self.env['res.company'].save_company_settings({  # mps-clean
            'mrp_mps_show_actual_demand': False,  # mps-clean
            'manufacturing_period': 'month',  # mps-clean
        })
        state = self.env['mrp.production.schedule'].get_mps_view_state()  # mps-clean
        self.assertEqual(state['default_period'], 'month')  # mps-clean
        self.assertIn('groups', state)  # mps-clean
        months = self.company.manufacturing_period_to_display_month  # mps-clean
        self.assertEqual(len(state['dates']), months)  # mps-clean

    def test_a10_manager_row_toggles_and_guard(self):  # mps-clean
        self.company.write({'mrp_mps_show_actual_demand': False})  # mps-clean
        base_user = self.env.ref('base.group_user').id  # mps-clean
        mrp_user = self.env.ref('mrp.group_mrp_user').id  # mps-clean
        plain = self.env['res.users'].create({  # mps-clean
            'name': 'MPS Non Manager',  # mps-clean
            'login': 'mps_non_manager_rs',  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'company_ids': [(6, 0, [self.company.id])],  # mps-clean
            'group_ids': [(6, 0, [base_user, mrp_user])],  # mps-clean
        })
        manager_company = self.env['res.company'].with_user(self.manager)  # mps-clean
        plain_company = self.env['res.company'].with_user(plain)  # mps-clean
        with self.assertRaises(AccessError):  # mps-clean
            plain_company.save_company_settings({  # mps-clean
                'mrp_mps_show_actual_demand': True,  # mps-clean
            })
        manager_company.save_company_settings({  # mps-clean
            'mrp_mps_show_actual_demand': True,  # mps-clean
            'mrp_mps_show_unknown_flag': True,  # mps-clean
        })
        self.assertTrue(self.company.mrp_mps_show_actual_demand)  # mps-clean
        self.assertFalse(hasattr(self.company, 'mrp_mps_show_unknown_flag'))  # mps-clean
        manager_company.save_company_settings({  # mps-clean
            'mrp_mps_show_actual_demand': False,  # mps-clean
        })
        self.assertFalse(self.company.mrp_mps_show_actual_demand)  # mps-clean

    def test_warehouse_default_callable(self):  # mps-clean
        field = self.env['mrp.production.schedule']._fields['warehouse_id']  # mps-clean
        self.assertTrue(callable(field.default))  # mps-clean
        defaults = self.env['mrp.production.schedule'].default_get([  # mps-clean
            'warehouse_id'
        ])
        self.assertEqual(defaults.get('warehouse_id'), self.warehouse.id)  # mps-clean


@tagged('post_install', '-at_install')
class TestMpsReplenishment(TestMpsCommon):  # mps-clean
    def _make_buy_schedule(self, **extra):  # mps-clean
        vals = {
            'product_id': self.raw_product.id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'forecast_target_qty': 10.0,  # mps-clean
        }
        vals.update(extra)
        return self._schedule_model().create(vals)  # mps-clean

    def test_a3_manual_replenish_and_trigger_skip(self):  # mps-clean
        raw = self._make_buy_schedule(replenish_trigger='manual')  # mps-clean
        raw.set_forecast_qty(0, 20.0)  # mps-clean
        raw.action_replenish(based_on_lead_time=False)  # mps-clean
        rfqs = self.env['purchase.order'].search([('origin', 'like', 'MPS')])  # mps-clean
        self.assertTrue(rfqs)
        raw_schedule = self.env['mrp.production.schedule'].search(  # mps-clean
            [('product_id', '=', self.raw_product.id)]  # mps-clean
        )
        state = raw_schedule.get_production_schedule_view_state()  # mps-clean
        rows = state[raw.id]['rows']  # mps-clean
        self.assertTrue(rows[0]['launched'] or rows[0]['to_relaunch'])  # mps-clean

    def test_a3_never_trigger_is_skipped(self):  # mps-clean
        top = self._make_schedule(replenish_trigger='never')  # mps-clean
        top.set_forecast_qty(0, 50.0)  # mps-clean
        top.action_replenish(based_on_lead_time=True)  # mps-clean
        mo_count = self.env['mrp.production'].search_count(  # mps-clean
            [('product_id', '=', self.top_product.id)]  # mps-clean
        )
        self.assertEqual(mo_count, 0)  # mps-clean

    def test_a3_separate_period_rfqs_and_automated_cron(self):  # mps-clean
        raw2 = self.make_product('RS-RAW-02', 'Raw Aluminum Bar', 3.0, 'buy')  # mps-clean
        self.env['product.supplierinfo'].create({  # mps-clean
            'partner_id': self.vendor.id,  # mps-clean
            'product_tmpl_id': raw2.product_tmpl_id.id,  # mps-clean
            'price': 3.0,
            'min_qty': 0.0,
            'delay': 1,
            'company_id': self.company.id,  # mps-clean
        })
        schedule = self._schedule_model().create({  # mps-clean
            'product_id': raw2.id,
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'forecast_target_qty': 0.0,  # mps-clean
            'replenish_trigger': 'automated',  # mps-clean
        })
        schedule.set_forecast_qty(0, 5.0)  # mps-clean
        schedule.set_forecast_qty(1, 7.0)  # mps-clean
        schedule.action_cron_replenish()  # mps-clean
        rfqs = self.env['purchase.order'].search([  # mps-clean
            ('origin', 'like', 'MPS'),  # mps-clean
            ('order_line.product_id', '=', raw2.id),  # mps-clean
        ])
        self.assertTrue(rfqs)
        planned_days = {fields.Date.to_date(rfq.date_planned) for rfq in rfqs}  # mps-clean
        self.assertEqual(len(planned_days), len(rfqs))  # mps-clean
        before = self.env['purchase.order'].search_count([  # mps-clean
            ('origin', 'like', 'MPS')
        ])
        raw = self._make_buy_schedule(replenish_trigger='manual')  # mps-clean
        raw.set_forecast_qty(0, 30.0)  # mps-clean
        schedule.action_cron_replenish()  # mps-clean
        after = self.env['purchase.order'].search_count([  # mps-clean
            ('origin', 'like', 'MPS')
        ])
        self.assertEqual(before, after)  # mps-clean

    def test_a3_kit_procurement_skips_scheduled_component(self):  # mps-clean
        kit_product = self.make_product(  # mps-clean
            'RS-KIT-01', 'Desk Kit', 1.0, 'manufacture'  # mps-clean
        )
        sched_comp = self.make_product(  # mps-clean
            'RS-KIT-COMP-A', 'Kit Screws', 1.0, 'buy'  # mps-clean
        )
        free_comp = self.make_product(  # mps-clean
            'RS-KIT-COMP-B', 'Kit Brackets', 1.0, 'buy'  # mps-clean
        )
        self.env['product.supplierinfo'].create({  # mps-clean
            'partner_id': self.vendor.id,  # mps-clean
            'product_tmpl_id': free_comp.product_tmpl_id.id,  # mps-clean
            'price': 1.0,
            'min_qty': 0.0,
            'delay': 0,
            'company_id': self.company.id,  # mps-clean
        })
        kit_bom = self.env['mrp.bom'].create({  # mps-clean
            'product_tmpl_id': kit_product.product_tmpl_id.id,  # mps-clean
            'product_qty': 1.0,
            'type': 'phantom',
            'bom_line_ids': [
                (0, 0, {'product_id': sched_comp.id, 'product_qty': 1.0}),  # mps-clean
                (0, 0, {'product_id': free_comp.id, 'product_qty': 2.0}),  # mps-clean
            ],
        })
        existing = self._schedule_model().create({  # mps-clean
            'product_id': sched_comp.id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
        })
        self.assertTrue(existing)
        kit_schedule = self._schedule_model().create({  # mps-clean
            'product_id': kit_product.id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'bom_id': kit_bom.id,
            'forecast_target_qty': 0.0,  # mps-clean
            'replenish_trigger': 'manual',  # mps-clean
        })
        kit_schedule.set_forecast_qty(0, 5.0)  # mps-clean
        kit_schedule.action_replenish(based_on_lead_time=False)  # mps-clean
        rfqs = self.env['purchase.order'].search([('origin', 'like', 'MPS')])  # mps-clean
        bought = rfqs.order_line.product_id  # mps-clean
        self.assertIn(free_comp, bought)  # mps-clean
        self.assertNotIn(sched_comp, bought)  # mps-clean

    def test_a3_manufacture_order_created(self):  # mps-clean
        top = self._make_schedule(forecast_target_qty=10.0)  # mps-clean
        top.set_forecast_qty(0, 25.0)  # mps-clean
        top.action_replenish(based_on_lead_time=False)  # mps-clean
        mos = self.env['mrp.production'].search(  # mps-clean
            [('product_id', '=', self.top_product.id)]  # mps-clean
        )
        self.assertTrue(mos)
        self.assertIn('MPS', mos[0].origin or '')  # mps-clean


@tagged('post_install', '-at_install')
class TestMpsR1Delta(TestMpsCommon):  # mps-clean
    def test_a7_bom_unit_conversion_without_rounding(self):  # A7
        """A7: BoM quantities convert to the schedule unit without rounding."""
        units = self.env.ref('uom.product_uom_unit')  # mps-clean
        box_uom = self.env['uom.uom'].create({
            'name': 'A7 Box (12 Units)',  # mps-clean
            'relative_uom_id': units.id,
            'relative_factor': 12.0,  # mps-clean
        })
        kit_product = self.env['product.product'].create({
            'name': 'A7 Phantom Kit',
            'default_code': 'RS-A7-KIT',  # mps-clean
            'type': 'consu',
            'is_storable': True,
            'standard_price': 1.0,
            'uom_id': box_uom.id,  # mps-clean
        })
        component = self.make_product('RS-A7-PCS', 'A7 Kit Screws', 1.0, 'buy')
        self.env['product.supplierinfo'].create({
            'partner_id': self.vendor.id,  # mps-clean
            'product_tmpl_id': component.product_tmpl_id.id,  # mps-clean
            'price': 1.0,
            'min_qty': 0.0,
            'delay': 0,
            'company_id': self.company.id,  # mps-clean
        })
        kit_bom = self.env['mrp.bom'].create({
            'product_tmpl_id': kit_product.product_tmpl_id.id,  # mps-clean
            'product_qty': 18.0,  # 18 pcs = 1.5 boxes of 12 pcs
            'uom_id': units.id,  # mps-clean
            'type': 'phantom',  # mps-clean
            'bom_line_ids': [
                (0, 0, {'product_id': component.id, 'product_qty': 2.0}),
            ],
        })
        schedule = self._schedule_model().create({
            'product_id': kit_product.id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'bom_id': kit_bom.id,  # mps-clean
            'forecast_target_qty': 0.0,  # mps-clean
            'replenish_trigger': 'manual',  # mps-clean
        })
        bom_line = kit_bom.bom_line_ids[:1]  # mps-clean
        # 18 pcs converted to Box is 1.5 Box: ratio 2 pcs / 1.5 Box = 4/3.
        self.assertAlmostEqual(
            schedule._get_indirect_demand_ratio_mps(kit_bom, bom_line),
            4.0 / 3.0,
            places=5,
        )
        schedule.set_forecast_qty(0, 10.0)  # mps-clean
        schedule.action_replenish(based_on_lead_time=False)  # mps-clean
        rfq_lines = self.env['purchase.order.line'].search([
            ('product_id', '=', component.id),  # mps-clean
            ('order_id.origin', 'like', 'MPS'),  # mps-clean
        ])
        self.assertEqual(1, len(rfq_lines))
        self.assertAlmostEqual(rfq_lines[0].product_uom_qty, 13.33, places=2)
        # A non-terminating conversion keeps the unrounded ratio: 10 pcs -> 0.8333
        # Box gives 2 / (10/12) = 2.4, not 2 / 0.84 = 2.381.
        kit_bom.write({'product_qty': 10.0})  # mps-clean
        self.assertAlmostEqual(
            schedule._get_indirect_demand_ratio_mps(kit_bom, bom_line),
            2.4,
            places=6,
        )
        schedule.set_forecast_qty(1, 10.0)  # mps-clean
        schedule.action_replenish(based_on_lead_time=False)  # mps-clean
        rfq_lines = self.env['purchase.order.line'].search([
            ('product_id', '=', component.id),  # mps-clean
            ('order_id.origin', 'like', 'MPS'),  # mps-clean
        ])
        self.assertAlmostEqual(
            sum(rfq_lines.mapped('product_uom_qty')) - 13.33,
            10.0 * 2.4,
            places=2,
        )
        # The indirect-demand tree ratio and the daily grid values keep rounding.
        kit_bom.write({'product_qty': 18.0})  # mps-clean
        component_schedule = self._schedule_model().with_context(  # mps-clean
            mps_no_explode=True
        ).create({
            'product_id': component.id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
        })
        state = (  # mps-clean
            schedule | component_schedule
        ).get_production_schedule_view_state()
        kit_rows = state[schedule.id]['rows']  # mps-clean
        component_rows = state[component_schedule.id]['rows']  # mps-clean
        self.assertAlmostEqual(10.0, kit_rows[0]['replenish_qty'], places=2)
        self.assertAlmostEqual(13.33, component_rows[0]['indirect_demand_qty'], places=2)

    def test_a8_forecast_and_indirect_demand_use_user_date(self):  # A8
        """A8: MPS dates follow the user's local date instead of the UTC date."""
        class FrozenDatetime(datetime):  # mps-clean
            @classmethod
            def now(cls, tz=None):  # mps-clean
                return cls(2026, 12, 27, 2, 0, 0)  # mps-clean

        user_tz = 'America/New_York'  # UTC-5: local date is 2026-12-26
        self.company.write({
            'manufacturing_period': 'day',  # mps-clean
            'manufacturing_period_to_display_day': 5,  # mps-clean
        })
        top = self._make_schedule(forecast_target_qty=10.0)  # mps-clean
        mid = self._schedule_model().search([
            ('product_id', '=', self.mid_product.id),  # mps-clean
            ('warehouse_id', '=', self.warehouse.id),  # mps-clean
            ('company_id', '=', self.company.id),  # mps-clean
        ], limit=1)
        self.assertTrue(mid)  # mps-clean
        with mock.patch('odoo.orm.fields_temporal.datetime', FrozenDatetime):  # mps-clean
            top_tz = top.with_context(tz=user_tz)  # mps-clean
            top_tz.set_forecast_qty(0, 40.0)  # mps-clean
            self.assertEqual([date(2026, 12, 26)], top.forecast_ids.mapped('date'))
            state = (  # mps-clean
                top_tz | mid.with_context(tz=user_tz)
            ).get_production_schedule_view_state()
            top_rows = state[top.id]['rows']  # mps-clean
            mid_rows = state[mid.id]['rows']  # mps-clean
            self.assertEqual('2026-12-26', top_rows[0]['date_start'])
            self.assertEqual('2026-12-27', top_rows[1]['date_start'])
            self.assertEqual(40.0, top_rows[0]['forecast_qty'])
            self.assertEqual(0.0, top_rows[1]['forecast_qty'])
            # The indirect-demand floor date is the user's today: the parent
            # replenishment shifted earlier lands on 2026-12-26, not 2026-12-27.
            self.assertGreater(top_rows[0]['replenish_qty'], 0.0)  # mps-clean
            self.assertAlmostEqual(
                top_rows[0]['replenish_qty'],
                mid_rows[0]['indirect_demand_qty'],
                places=2,
            )
            self.assertEqual(0.0, mid_rows[1]['indirect_demand_qty'])
        # With a zero lead time the procurement deadline is the user's today,
        # so a period starting 2026-12-27 is not eligible to launch yet.
        lead_product = self.make_product(  # mps-clean
            'RS-A8-BUY', 'A8 Buy Part', 5.0, 'buy'  # mps-clean
        )
        self.env['product.supplierinfo'].create({
            'partner_id': self.vendor.id,  # mps-clean
            'product_tmpl_id': lead_product.product_tmpl_id.id,  # mps-clean
            'price': 5.0,
            'min_qty': 0.0,
            'delay': 0,
            'company_id': self.company.id,  # mps-clean
        })
        lead_schedule = self._schedule_model().create({
            'product_id': lead_product.id,  # mps-clean
            'warehouse_id': self.warehouse.id,  # mps-clean
            'company_id': self.company.id,  # mps-clean
            'forecast_target_qty': 0.0,  # mps-clean
        })
        with mock.patch('odoo.orm.fields_temporal.datetime', FrozenDatetime):  # mps-clean
            lead_tz = lead_schedule.with_context(tz=user_tz)  # mps-clean
            lead_tz.set_forecast_qty(1, 10.0)  # mps-clean
            lead_rows = lead_tz.get_production_schedule_view_state()[  # mps-clean
                lead_schedule.id
            ]['rows']
            self.assertEqual('2026-12-27', lead_rows[1]['date_start'])
            self.assertFalse(lead_rows[1]['to_launch'])
            self.assertFalse(lead_rows[1]['to_replenish'])
            self.assertTrue(lead_rows[1]['forced_replenish'])
