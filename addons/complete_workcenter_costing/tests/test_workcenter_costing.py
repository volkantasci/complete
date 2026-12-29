# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestWorkcenterCosting(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref('mrp.group_mrp_manager')
        cls.env.user.group_ids |= cls.env.ref('mrp.group_mrp_routings')
        cls.company = cls.env.company
        cls.workcenter = cls.env['mrp.workcenter'].create({'name': 'WC Component'})
        cls.product = cls.env['product.product'].create({
            'name': 'WC Costed Product',
            'is_storable': True,
        })
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id

    def _component(self, **vals):
        defaults = {
            'workcenter_id': self.workcenter.id,
            'name': 'Component',
            'cost_type': 'energy',
            'cost_basis': 'hourly',
            'amount': 10.0,
        }
        defaults.update(vals)
        return self.env['complete.workcenter.cost.component'].create(defaults)

    def _make_mo(self, workcenter=None, operation_name='Op', time_cycle=60.0, qty=1.0):
        workcenter = workcenter or self.workcenter
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.product.product_tmpl_id.id,
            'product_qty': qty,
            'operation_ids': [
                Command.create({
                    'name': operation_name,
                    'workcenter_id': workcenter.id,
                    'time_cycle_manual': time_cycle,
                }),
            ],
        })
        mo = self.env['mrp.production'].create({
            'product_id': self.product.id,
            'bom_id': bom.id,
            'product_qty': qty,
        })
        mo.action_confirm()
        return mo

    def test_01_hourly_and_monthly_conversion(self):
        comp = self._component(cost_basis='hourly', amount=12.5)
        self.assertAlmostEqual(12.5, comp.hourly_cost, places=4)
        self.assertAlmostEqual(176.0, self.workcenter.monthly_planned_hours)
        monthly = self._component(
            name='Depreciation', cost_type='depreciation',
            cost_basis='monthly', amount=1760.0,
        )
        self.assertAlmostEqual(10.0, monthly.hourly_cost, places=4)
        self.assertAlmostEqual(22.5, self.workcenter.component_costs_hour, places=4)
        # Changing hours or amount recalculates the hourly rate.
        self.workcenter.monthly_planned_hours = 88.0
        monthly.invalidate_recordset(['hourly_cost'])
        self.assertAlmostEqual(20.0, monthly.hourly_cost, places=4)
        self.assertAlmostEqual(32.5, self.workcenter.component_costs_hour, places=4)
        monthly.amount = 880.0
        self.assertAlmostEqual(10.0, monthly.hourly_cost, places=4)

    def test_02_zero_or_negative_monthly_hours(self):
        monthly = self._component(cost_basis='monthly', amount=176.0)
        self.workcenter.monthly_planned_hours = 0.0
        self.assertAlmostEqual(0.0, monthly.hourly_cost, places=4)
        with self.assertRaises(ValidationError):
            self.workcenter.monthly_planned_hours = -10.0

    def test_03_standard_hourly_cost_with_components(self):
        wc = self.env['mrp.workcenter'].create({'name': 'Manual WC', 'costs_hour': 70.0})
        self.assertEqual(70.0, wc.costs_hour)
        self.assertFalse(wc.has_cost_components)
        self.assertEqual(70.0, wc.effective_hourly_cost)
        self.env['complete.workcenter.cost.component'].create({
            'workcenter_id': wc.id,
            'name': 'Energy',
            'cost_type': 'energy',
            'cost_basis': 'hourly',
            'amount': 10.0,
        })
        self.assertTrue(wc.has_cost_components)
        self.assertAlmostEqual(10.0, wc.costs_hour, places=4)
        self.assertEqual(10.0, wc.effective_hourly_cost)
        self.env['complete.workcenter.cost.component'].create({
            'workcenter_id': wc.id,
            'name': 'Labor',
            'cost_type': 'labor',
            'cost_basis': 'hourly',
            'amount': 25.0,
        })
        self.assertAlmostEqual(35.0, wc.costs_hour, places=4)
        # Removing the last component restores the preserved manual rate.
        wc.cost_component_ids.unlink()
        self.assertFalse(wc.has_cost_components)
        self.assertAlmostEqual(70.0, wc.costs_hour, places=4)
        self.assertEqual(70.0, wc.effective_hourly_cost)

    def test_04_manual_report_fallback_without_components(self):
        wc = self.env['mrp.workcenter'].create({'name': 'Plain WC', 'costs_hour': 60.0})
        mo = self._make_mo(workcenter=wc, time_cycle=30.0, qty=2.0)
        wo = mo.workorder_ids
        wo.write({'duration_expected': 30.0, 'cost_mode': 'estimated'})
        row = self.env['complete.workcenter.cost.report'].search(
            [('workorder_id', '=', wo.id)]
        )
        self.assertEqual(1, len(row))
        self.assertAlmostEqual(0.5, row.hours, places=2)
        self.assertAlmostEqual(30.0, row.total_cost, places=2)
        self.assertAlmostEqual(30.0, row.other_cost, places=2)
        for fname in ('energy_cost', 'depreciation_cost', 'tooling_cost',
                      'maintenance_cost', 'labor_cost', 'overhead_cost'):
            self.assertAlmostEqual(0.0, row[fname], places=2)
        self.assertEqual(self.company.currency_id, row.currency_id)

    def test_05_report_components_breakdown_and_units(self):
        wc = self.workcenter
        self._component(name='Energy', cost_type='energy', amount=10.0)
        self._component(name='Labor', cost_type='labor', amount=20.0)
        mo = self._make_mo(workcenter=wc, operation_name='Milling', time_cycle=30.0)
        wo = mo.workorder_ids
        wo.write({'duration_expected': 30.0, 'cost_mode': 'estimated', 'qty_produced': 1.0})
        row = self.env['complete.workcenter.cost.report'].search(
            [('workorder_id', '=', wo.id)]
        )
        self.assertEqual(1, len(row))
        self.assertEqual(wc, row.workcenter_id)
        self.assertEqual(mo, row.production_id)
        self.assertEqual(self.product, row.product_id)
        self.assertEqual('Milling', row.operation_name)
        self.assertAlmostEqual(0.5, row.hours, places=2)
        self.assertAlmostEqual(5.0, row.energy_cost, places=2)
        self.assertAlmostEqual(10.0, row.labor_cost, places=2)
        self.assertAlmostEqual(15.0, row.total_cost, places=2)
        self.assertAlmostEqual(30.0, row.hourly_rate, places=2)
        self.assertAlmostEqual(15.0, row.unit_cost, places=2)
        self.assertEqual(1.0, row.qty_produced)

    def test_06_report_grouping_and_filters(self):
        wc = self.workcenter
        self._component(name='Energy', cost_type='energy', amount=10.0)
        mo = self._make_mo(workcenter=wc, operation_name='Turning', time_cycle=30.0)
        wo = mo.workorder_ids
        wo.write({'duration_expected': 30.0, 'cost_mode': 'estimated'})
        Report = self.env['complete.workcenter.cost.report']
        groups = Report._read_group(
            [('workorder_id', '=', wo.id)], ['workcenter_id'], ['total_cost:sum', 'hours:sum']
        )
        self.assertEqual(1, len(groups))
        wc_group, total, hours = groups[0]
        self.assertEqual(wc, wc_group)
        self.assertAlmostEqual(5.0, total, places=2)
        self.assertAlmostEqual(0.5, hours, places=2)
        by_product = Report._read_group(
            [('workorder_id', '=', wo.id)], ['product_id'], ['total_cost:sum']
        )
        self.assertEqual(self.product, by_product[0][0])
        by_mo = Report._read_group(
            [('workorder_id', '=', wo.id)], ['production_id'], ['total_cost:sum']
        )
        self.assertEqual(mo, by_mo[0][0])
        # Filter by work center excludes others.
        other_wc = self.env['mrp.workcenter'].create({'name': 'Other WC'})
        self.assertFalse(Report.search([('workcenter_id', '=', other_wc.id)]))
        self.assertTrue(Report.search([('workcenter_id', '=', wc.id)]))

    def test_07_report_multiple_work_orders_per_mo(self):
        wc = self.workcenter
        self._component(name='Energy', cost_type='energy', amount=10.0)
        self.product2 = self.env['product.product'].create(
            {'name': 'WC Two Op Product', 'is_storable': True}
        )
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': self.product2.product_tmpl_id.id,
            'product_qty': 1.0,
            'operation_ids': [
                Command.create({'name': 'Op A', 'workcenter_id': wc.id, 'time_cycle_manual': 30.0}),
                Command.create({'name': 'Op B', 'workcenter_id': wc.id, 'time_cycle_manual': 15.0}),
            ],
        })
        mo = self.env['mrp.production'].create({
            'product_id': self.product2.id,
            'bom_id': bom.id,
            'product_qty': 1.0,
        })
        mo.action_confirm()
        self.assertEqual(2, len(mo.workorder_ids))
        for wo, expected in zip(mo.workorder_ids, (30.0, 15.0), strict=False):
            wo.write({'duration_expected': expected, 'cost_mode': 'estimated'})
        rows = self.env['complete.workcenter.cost.report'].search(
            [('production_id', '=', mo.id)]
        )
        self.assertEqual(2, len(rows))
        self.assertAlmostEqual(7.5, sum(rows.mapped('total_cost')), places=2)

    def test_08_actual_duration_mode_uses_stored_duration(self):
        wc = self.workcenter
        self._component(name='Energy', cost_type='energy', amount=10.0)
        mo = self._make_mo(workcenter=wc, time_cycle=30.0)
        wo = mo.workorder_ids
        wo.time_ids.unlink()
        loss = self.env['mrp.workcenter.productivity.loss'].search(
            [('loss_type', '=', 'productive')], limit=1
        )
        now = fields.Datetime.now().replace(microsecond=0)
        self.env['mrp.workcenter.productivity'].create({
            'workorder_id': wo.id,
            'workcenter_id': wc.id,
            'loss_id': loss.id,
            'date_start': now - timedelta(hours=1),
            'date_end': now,
        })
        wo.write({'cost_mode': 'actual'})
        self.assertAlmostEqual(60.0, wo.duration, places=2)
        row = self.env['complete.workcenter.cost.report'].search(
            [('workorder_id', '=', wo.id)]
        )
        self.assertAlmostEqual(1.0, row.hours, places=2)
        self.assertAlmostEqual(10.0, row.total_cost, places=2)

    def test_09_workorder_rate_fallback_in_fallback_report(self):
        wc = self.env['mrp.workcenter'].create({'name': 'Fallback WC', 'costs_hour': 60.0})
        mo = self._make_mo(workcenter=wc, time_cycle=60.0)
        wo = mo.workorder_ids
        wo.write({'duration_expected': 60.0, 'cost_mode': 'estimated'})
        row = self.env['complete.workcenter.cost.report'].search(
            [('workorder_id', '=', wo.id)]
        )
        self.assertAlmostEqual(60.0, row.total_cost, places=2)
        wo.write({'costs_hour': 120.0})
        self.env['complete.workcenter.cost.report'].invalidate_model()
        row = self.env['complete.workcenter.cost.report'].search(
            [('workorder_id', '=', wo.id)]
        )
        self.assertAlmostEqual(120.0, row.total_cost, places=2)

    def test_10_live_cost_open_vs_done_and_cancelled(self):
        wc = self.env['mrp.workcenter'].create({'name': 'Live WC', 'costs_hour': 100.0})
        mo = self._make_mo(workcenter=wc, time_cycle=60.0)
        wo = mo.workorder_ids
        now = datetime(2026, 6, 1, 12, 0, 0)
        loss = self.env['mrp.workcenter.productivity.loss'].search(
            [('loss_type', '=', 'productive')], limit=1
        )
        Productivity = self.env['mrp.workcenter.productivity']
        # Closed log: 30 minutes.
        Productivity.create({
            'workorder_id': wo.id,
            'workcenter_id': wc.id,
            'loss_id': loss.id,
            'date_start': now - timedelta(hours=2),
            'date_end': now - timedelta(minutes=90),
        })
        # Open log: started 30 minutes before the frozen now.
        Productivity.create({
            'workorder_id': wo.id,
            'workcenter_id': wc.id,
            'loss_id': loss.id,
            'date_start': now - timedelta(minutes=30),
            'date_end': False,
        })
        wo.write({'state': 'progress'})
        wc_live = wc.with_context(wc_costing_now=now)
        self.assertEqual(1, wc_live.open_workorder_count)
        self.assertAlmostEqual(1.0, wc_live.live_hours, places=4)
        self.assertAlmostEqual(100.0, wc_live.live_cost, places=2)
        # Done work order is excluded.
        wo.write({'state': 'done'})
        wc_done = wc.with_context(wc_costing_now=now)
        self.assertEqual(0, wc_done.open_workorder_count)
        self.assertEqual(0.0, wc_done.live_hours)
        # Cancelled work order is excluded.
        wo.write({'state': 'cancel'})
        wc_cancel = wc.with_context(wc_costing_now=now)
        self.assertEqual(0, wc_cancel.open_workorder_count)
        self.assertEqual(0.0, wc_cancel.live_cost)

    def test_11_live_cost_no_components_and_multiple_workorders(self):
        wc = self.env['mrp.workcenter'].create({'name': 'Live Multi WC', 'costs_hour': 50.0})
        mo1 = self._make_mo(workcenter=wc, time_cycle=60.0)
        wo1 = mo1.workorder_ids
        wo1.write({'state': 'progress'})
        loss = self.env['mrp.workcenter.productivity.loss'].search(
            [('loss_type', '=', 'productive')], limit=1
        )
        now = datetime(2026, 6, 1, 12, 0, 0)
        Productivity = self.env['mrp.workcenter.productivity']
        Productivity.create({
            'workorder_id': wo1.id,
            'workcenter_id': wc.id,
            'loss_id': loss.id,
            'date_start': now - timedelta(minutes=20),
            'date_end': False,
        })
        wc_live = wc.with_context(wc_costing_now=now)
        self.assertEqual(1, wc_live.open_workorder_count)
        self.assertAlmostEqual(20.0 / 60.0, wc_live.live_hours, places=4)
        self.assertAlmostEqual(50.0 * 20.0 / 60.0, wc_live.live_cost, places=2)
        # With components, the component total hourly rate drives the live cost.
        self.env['complete.workcenter.cost.component'].create({
            'workcenter_id': wc.id,
            'name': 'Energy',
            'cost_type': 'energy',
            'cost_basis': 'hourly',
            'amount': 30.0,
        })
        wc_live = wc.with_context(wc_costing_now=now)
        self.assertAlmostEqual(30.0 * 20.0 / 60.0, wc_live.live_cost, places=2)

    def test_12_report_and_live_cost_access(self):
        monthly = self._component(cost_basis='monthly', amount=176.0)
        manager = new_test_user(
            self.env, 'wc_costing_manager', 'mrp.group_mrp_manager',
            company_id=self.company.id, company_ids=[Command.set([self.company.id])],
        )
        plain = new_test_user(
            self.env, 'wc_costing_plain', 'mrp.group_mrp_user',
            company_id=self.company.id, company_ids=[Command.set([self.company.id])],
        )
        user = new_test_user(
            self.env, 'wc_costing_user', 'base.group_user',
            company_id=self.company.id, company_ids=[Command.set([self.company.id])],
        )
        # A manager can read the cost component and the report model.
        self.assertTrue(
            self.env['complete.workcenter.cost.component'].with_user(manager).search([])
        )
        self.assertTrue(
            self.env['complete.workcenter.cost.report'].with_user(manager).search([]) is not None
        )
        # A plain MRP user cannot write a cost component.
        with self.assertRaises(AccessError):
            monthly.with_user(plain).write({'amount': 10.0})
        # A user without manufacturing rights cannot read the report.
        with self.assertRaises(AccessError):
            self.env['complete.workcenter.cost.report'].with_user(user).search([])

    def test_13_views_actions_and_menus(self):
        model = self.env['mrp.workcenter']
        form = model.get_view(view_type='form')['arch']
        self.assertIn('cost_component_ids', form)
        self.assertIn('monthly_planned_hours', form)
        self.assertIn('live_cost', form)
        list_arch = model.get_view(view_type='list')['arch']
        self.assertIn('live_cost', list_arch)
        report_action = self.env.ref(
            'complete_workcenter_costing.workcenter_cost_report_action'
        )
        self.assertEqual('complete.workcenter.cost.report', report_action.res_model)
        self.assertEqual('workcenter-cost-analysis', report_action.path)
        for mode in ('graph', 'pivot', 'list', 'form'):
            self.assertIn(mode, report_action.view_mode)
        report_model = self.env['complete.workcenter.cost.report']
        for view_type in ('list', 'form', 'pivot', 'graph', 'search'):
            self.assertIn('arch', report_model.get_view(view_type=view_type))
        live_action = self.env.ref(
            'complete_workcenter_costing.live_workcenter_cost_action'
        )
        self.assertEqual('mrp.workcenter', live_action.res_model)
        live_menu = self.env.ref(
            'complete_workcenter_costing.live_workcenter_cost_menu'
        )
        self.assertEqual(
            self.env.ref('mrp.menu_mrp_reporting'), live_menu.parent_id
        )
        report_menu = self.env.ref(
            'complete_workcenter_costing.workcenter_cost_report_menu'
        )
        self.assertEqual(
            self.env.ref('mrp.menu_mrp_reporting'), report_menu.parent_id
        )