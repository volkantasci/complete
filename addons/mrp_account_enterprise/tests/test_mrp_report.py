# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestMrpAccountEnterprise(TransactionCase):  # costing
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for xmlid in (
            'mrp.group_mrp_routings',
            'mrp.group_mrp_byproducts',
            'mrp.group_mrp_manager',
            'analytic.group_analytic_accounting',
        ):
            cls.env.user.group_ids |= cls.env.ref(xmlid)
        cls.company = cls.env.company
        cls.warehouse = (
            cls.env['stock.warehouse'].search(
                [('company_id', '=', cls.company.id)],
                limit=1,
            )
        )
        cls.stock_location = (cls.warehouse.lot_stock_id)
        cls.prod_location = (
            cls.env['stock.location'].search(
                [
                    ('usage', '=', 'production'),
                    ('company_id', '=', cls.company.id),
                ],
                limit=1,
            )
        )
        cls.categ = (
            cls.env['product.category'].create({
                'name': 'Costing Category',
                'property_cost_method': 'fifo',
            })
        )
        cls.finished = (
            cls.env['product.product'].create({
                'name': 'Costed Finished Good',
                'is_storable': True,
                'standard_price': 0.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.component = (
            cls.env['product.product'].create({
                'name': 'Costed Component',
                'is_storable': True,
                'standard_price': 10.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.byproduct = (
            cls.env['product.product'].create({
                'name': 'Costed Byproduct',
                'is_storable': True,
                'standard_price': 0.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.workcenter = (
            cls.env['mrp.workcenter'].create({
                'name': 'Costing Workcenter',
                'costs_hour': 60.0,
                'time_efficiency': 100.0,
                'time_start': 5.0,
                'time_stop': 5.0,
            })
        )
        cls.bom = (
            cls.env['mrp.bom'].create({
                'product_tmpl_id': cls.finished.product_tmpl_id.id,
                'product_id': cls.finished.id,
                'product_qty': 2.0,
                'bom_line_ids': [
                    Command.create({
                        'product_id': cls.component.id,
                        'product_qty': 4.0,
                    }),
                ],
                'byproduct_ids': [
                    Command.create({
                        'product_id': cls.byproduct.id,
                        'product_qty': 1.0,
                        'cost_share': 10.0,
                    }),
                ],
            })
        )
        cls.operation = (
            cls.env['mrp.routing.workcenter'].create({
                'name': 'Costing Operation',
                'bom_id': cls.bom.id,
                'workcenter_id': cls.workcenter.id,
                'time_cycle_manual': 20.0,
            })
        )
        cls.analytic_plan = (
            cls.env['account.analytic.plan'].create({
                'name': 'Costing Plan',
            })
        )
        cls.analytic_account = (
            cls.env['account.analytic.account'].create({
                'name': 'Costing Account',
                'plan_id': cls.analytic_plan.id,
            })
        )
        distribution = {str(cls.analytic_account.id): 100.0}
        cls.workcenter.analytic_distribution = distribution

    def _build_mo(self, quantity=2.0, extra_cost=0.0):
        quant_payload = (
            self.env['stock.quant']
            .with_context(inventory_mode=True)
            .create([
                {
                    'product_id': self.component.id,
                    'inventory_quantity': 100.0,
                    'location_id': self.stock_location.id,
                }
            ])
        )
        quant_payload.action_apply_inventory()
        mo = (
            self.env['mrp.production'].create({
                'product_id': self.finished.id,
                'bom_id': self.bom.id,
                'product_qty': quantity,
                'extra_cost': extra_cost,
            })
        )
        mo.action_confirm()
        mo.extra_cost = extra_cost
        mo.qty_producing = quantity
        mo.button_mark_done()
        return mo

    def _cost_row(self, mo):
        rows = (
            self.env['mrp.report'].search(
                [('production_id', '=', mo.id)]
            )
        )
        return rows

    def test_report_cost_breakdown(self):  # breakdown
        mo = self._build_mo(2.0, extra_cost=3.0)
        mo.workorder_ids.write({
            'duration_expected': 30.0,
            'cost_mode': 'estimated',
            'costs_hour': 60.0,
        })
        report = self._cost_row(mo)
        self.assertEqual(1, len(report))
        row = report[0]
        # 4 components * 10 standard price consumed from inventory = 40
        expected = (
            ('component_cost', 40.0),
            ('workcenter_cost', 30.0),
            ('extra_cost', 6.0),
            ('total_cost', 76.0),
            ('qty_produced', 2.0),
            ('yield_rate', 100.0),
            ('unit_cost', 76.0 * 0.9 / 2.0),
            ('unit_component_cost', 40.0 * 0.9 / 2.0),
            ('unit_workcenter_cost', 30.0 * 0.9 / 2.0),
            ('byproduct_cost', 76.0 / 2.0),
            ('duration', 30.0),
        )
        for fname, value in expected:
            self.assertAlmostEqual(row[fname], value, places=2)

    def test_report_weighted_averages(self):  # averages
        mo1 = self._build_mo(2.0, extra_cost=0.0)
        mo2 = self._build_mo(4.0, extra_cost=0.0)
        domain = [('production_id', 'in', [mo1.id, mo2.id])]
        rows = self.env['mrp.report'].search(domain)
        self.assertEqual(2, len(rows))
        groups = (
            self.env['mrp.report']._read_group(
                domain,
                ['product_id'],
                ['unit_cost:avg', 'qty_produced:sum', 'yield_rate:avg'],
            )
        )
        self.assertEqual(1, len(groups))
        _product, unit_avg, qty_sum, yield_avg = groups[0]  # row
        overall_qty = sum(r.qty_produced for r in rows)
        expected_unit = (
            sum(r.unit_cost * r.qty_produced for r in rows) / overall_qty
        )
        for actual, wanted in (
            (qty_sum, 6.0),
            (unit_avg, expected_unit),
            (yield_avg, 100.0),
        ):
            self.assertAlmostEqual(actual, wanted, places=2)

    def test_workcenter_actual_duration(self):  # actual mode
        mo = self._build_mo(2.0, extra_cost=0.0)
        wo = mo.workorder_ids
        wo.time_ids.unlink()
        wo.cost_mode = 'actual'
        loss = (
            self.env['mrp.workcenter.productivity.loss'].search(
                [('loss_type', '=', 'productive')],
                limit=1,
            )
        )
        timestamp = fields.Datetime.now().replace(microsecond=0)
        Productivity = self.env['mrp.workcenter.productivity']
        Productivity.create({
            'workorder_id': wo.id,
            'workcenter_id': self.workcenter.id,
            'loss_id': loss.id,
            'date_start': timestamp - timedelta(minutes=15),
            'date_end': timestamp,
            'company_id': self.company.id,
        })
        row = (
            self.env['mrp.report'].search(
                [('production_id', '=', mo.id)],
                limit=1,
            )
        )
        self.assertAlmostEqual(15.0, row.duration, delta=0.1)
        self.assertAlmostEqual(15.0, row.workcenter_cost, places=2)

    def test_report_access_and_company_scope(self):  # acl scope
        from odoo.exceptions import AccessError
        mo = self._build_mo(1.0, extra_cost=0.0)
        company_b = (
            self.env['res.company'].create({
                'name': 'Costing Company B',
            })
        )
        mo_b = (
            self.env['mrp.production'].create({
                'product_id': self.finished.id,
                'product_qty': 1.0,
                'company_id': company_b.id,
            })
        )
        mo_b.sudo().write({
            'state': 'done',
            'date_finished': fields.Datetime.now(),
        })
        companies = [self.company.id, company_b.id]
        manager = new_test_user(
            self.env,
            'costing_manager',
            'mrp.group_mrp_manager',
            company_id=self.company.id,
            company_ids=[Command.set(companies)],
        )
        user = new_test_user(
            self.env,
            'costing_user',
            'mrp.group_mrp_user',
            company_id=self.company.id,
            company_ids=[Command.set([self.company.id])],
        )
        report_as_manager = self.env['mrp.report'].with_user(manager)
        domain = [('production_id', 'in', [mo.id, mo_b.id])]
        scoped = (
            report_as_manager
            .with_context(allowed_company_ids=[self.company.id])
            .search(domain)
        )
        self.assertEqual(scoped.mapped('production_id'), mo)
        unscoped = (
            report_as_manager
            .with_context(allowed_company_ids=companies)
            .search(domain)
        )
        found_ids = set(unscoped.mapped('production_id').ids)
        self.assertEqual(found_ids, {mo.id, mo_b.id})
        self.assertRaises(
            AccessError,
            self.env['mrp.report'].with_user(user).search,
            [],
        )

    def test_dashboard_action_and_views(self):  # action
        action = (
            self.env.ref(
                'mrp_account_enterprise.mrp_report_dashboard_action'
            )
        )
        self.assertEqual(action.name, 'Production Analysis')
        self.assertEqual(action.path, 'production-analysis')
        self.assertEqual(action.res_model, 'mrp.report')
        self.assertIn('graph', action.view_mode)
        self.assertIn('pivot', action.view_mode)
        for xmlid in (
            'mrp_report_graph_view',
            'mrp_report_pivot_view',
            'mrp_report_tree_view',
            'mrp_report_form_view',
            'mrp_report_search_view',
        ):
            view = self.env.ref('mrp_account_enterprise.' + xmlid)
            self.assertEqual(view.model, 'mrp.report')

    def test_workcenter_views_have_analytic_distribution(self):  # views
        model = self.env['mrp.workcenter']
        view = model.get_view(view_type='form')
        self.assertIn('analytic_distribution', view['arch'])
        list_view = model.get_view(view_type='list')
        self.assertIn('analytic_distribution', list_view['arch'])

    def test_a5_operation_duration_from_workorder(self):  # A5
        """A5: duration and work-center cost use the work order stored duration."""
        workcenter = self.env['mrp.workcenter'].create({
            'name': 'A5 Costing Workcenter',
            'costs_hour': 100.0,
            'time_efficiency': 100.0,
            'time_start': 0.0,
            'time_stop': 0.0,
        })
        product = self.env['product.product'].create({
            'name': 'A5 Costed Finished',
            'is_storable': True,
            'standard_price': 0.0,
            'categ_id': self.categ.id,
        })
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id,
            'product_id': product.id,
            'product_qty': 2.0,
            'bom_line_ids': [
                Command.create({
                    'product_id': self.component.id,
                    'product_qty': 4.0,
                }),
            ],
        })
        self.env['mrp.routing.workcenter'].create({
            'name': 'A5 Costing Operation',
            'bom_id': bom.id,
            'workcenter_id': workcenter.id,
            'time_cycle_manual': 30.0,
        })
        quant = (
            self.env['stock.quant']
            .with_context(inventory_mode=True)
            .create([{
                'product_id': self.component.id,
                'inventory_quantity': 100.0,
                'location_id': self.stock_location.id,
            }])
        )
        quant.action_apply_inventory()
        mo = self.env['mrp.production'].create({
            'product_id': product.id,
            'bom_id': bom.id,
            'product_qty': 2.0,
        })
        mo.action_confirm()
        workorder = mo.workorder_ids
        self.assertEqual(1, len(workorder))
        workorder.time_ids.unlink()
        loss = (
            self.env['mrp.workcenter.productivity.loss']
            .search([('loss_type', '=', 'productive')], limit=1)
        )
        timestamp = fields.Datetime.now().replace(microsecond=0)
        Productivity = self.env['mrp.workcenter.productivity']
        # Two operators logging one hour in parallel: the stored duration is 60.
        for _operator in range(2):
            Productivity.create({
                'workorder_id': workorder.id,
                'workcenter_id': workcenter.id,
                'loss_id': loss.id,
                'date_start': timestamp - timedelta(hours=1),
                'date_end': timestamp,
                'company_id': self.company.id,
            })
        self.assertAlmostEqual(60.0, workorder.duration, places=2)
        self.assertAlmostEqual(
            120.0, sum(workorder.time_ids.mapped('duration')), places=2
        )
        mo.qty_producing = 2.0
        mo.button_mark_done()
        self.assertEqual('done', mo.state)
        row = self.env['mrp.report'].search(
            [('production_id', '=', mo.id)], limit=1
        )
        self.assertEqual(1, len(row))
        self.assertAlmostEqual(60.0, row.duration, places=2)
        self.assertAlmostEqual(30.0, row.unit_duration, places=2)
        self.assertAlmostEqual(100.0, row.workcenter_cost, places=2)
        self.assertAlmostEqual(50.0, row.unit_workcenter_cost, places=2)
        self.assertAlmostEqual(40.0, row.component_cost, places=2)
        self.assertAlmostEqual(140.0, row.total_cost, places=2)
        self.assertAlmostEqual(70.0, row.unit_cost, places=2)
        # The work order's own rate wins over the work center rate when set.
        workorder.write({'costs_hour': 200.0})
        self.env['mrp.report'].invalidate_model()
        row = self.env['mrp.report'].search(
            [('production_id', '=', mo.id)], limit=1
        )
        self.assertAlmostEqual(200.0, row.workcenter_cost, places=2)
        # Estimated mode: a non-zero expected duration replaces the stored one.
        workorder.write({
            'cost_mode': 'estimated',
            'duration_expected': 45.0,
            'costs_hour': 0.0,
        })
        self.env['mrp.report'].invalidate_model()
        row = self.env['mrp.report'].search(
            [('production_id', '=', mo.id)], limit=1
        )
        self.assertAlmostEqual(45.0, row.duration, places=2)
        self.assertAlmostEqual(22.5, row.unit_duration, places=2)
        self.assertAlmostEqual(75.0, row.workcenter_cost, places=2)
        # A zero expected duration falls back to the stored duration.
        workorder.write({'duration_expected': 0.0})
        self.env['mrp.report'].invalidate_model()
        row = self.env['mrp.report'].search(
            [('production_id', '=', mo.id)], limit=1
        )
        self.assertAlmostEqual(60.0, row.duration, places=2)
        self.assertAlmostEqual(100.0, row.workcenter_cost, places=2)
