# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestWorkorderEmployeeCost(TransactionCase):  # labor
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
        cls.analytic_plan = (
            cls.env['account.analytic.plan'].create({
                'name': 'Production Labor Plan',
            })
        )
        cls.analytic_account = (
            cls.env['account.analytic.account'].create({
                'name': 'Production Labor Account',
                'plan_id': cls.analytic_plan.id,
            })
        )
        cls.categ = (
            cls.env['product.category'].create({
                'name': 'Labor Cost Category',
                'property_cost_method': 'fifo',
            })
        )
        cls.finished = (
            cls.env['product.product'].create({
                'name': 'Labor Cost Finished',
                'is_storable': True,
                'standard_price': 0.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.component = (
            cls.env['product.product'].create({
                'name': 'Labor Cost Component',
                'is_storable': True,
                'standard_price': 10.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.workcenter = (
            cls.env['mrp.workcenter'].create({
                'name': 'Labor Cost Workcenter',
                'costs_hour': 60.0,
                'employee_costs_hour': 40.0,
                'time_efficiency': 100.0,
                'time_start': 5.0,
                'time_stop': 5.0,
                'analytic_distribution': {
                    str(cls.analytic_account.id): 100.0,
                },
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
            })
        )
        cls.operation = (
            cls.env['mrp.routing.workcenter'].create({
                'name': 'Labor Cost Operation',
                'bom_id': cls.bom.id,
                'workcenter_id': cls.workcenter.id,
                'time_cycle_manual': 30.0,
                'employee_ratio': 1.5,
            })
        )
        cls.employee_a = (
            cls.env['hr.employee'].create({
                'name': 'Employee Alpha',
                'company_id': cls.company.id,
                'hourly_cost': 20.0,
            })
        )
        cls.employee_b = (
            cls.env['hr.employee'].create({
                'name': 'Employee Beta',
                'company_id': cls.company.id,
                'hourly_cost': 30.0,
            })
        )
        cls.loss = (
            cls.env['mrp.workcenter.productivity.loss'].search(
                [('loss_type', '=', 'productive')],
                limit=1,
            )
        )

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
        return mo

    def _log_timer(self, workorder, employee, minutes):
        timestamp = fields.Datetime.now().replace(microsecond=0)
        return (
            self.env['mrp.workcenter.productivity'].create({
                'workorder_id': workorder.id,
                'workcenter_id': self.workcenter.id,
                'employee_id': employee.id,
                'loss_id': self.loss.id,
                'date_start': timestamp - timedelta(minutes=minutes),
                'date_end': timestamp,
                'company_id': self.company.id,
            })
        )

    def _report_row(self, mo, limit=1):
        self.env['mrp.report'].invalidate_model()
        return (
            self.env['mrp.report'].search(
                [('production_id', '=', mo.id)],
                limit=limit,
            )
        )

    def _assert_cost_pairs(self, row, pairs):
        for fname, value in pairs:
            self.assertAlmostEqual(row[fname], value, places=2)

    def test_employee_analytic_lines_created_per_employee(self):  # lines
        mo = self._build_mo()
        wo = mo.workorder_ids
        self._log_timer(wo, self.employee_a, 30.0)
        self._log_timer(wo, self.employee_b, 15.0)
        wo._compute_duration()
        lines = wo.employee_analytic_account_line_ids  # entries
        self.assertEqual(2, len(lines))
        by_emp = {line.employee_id: line for line in lines}  # map
        for wanted in (self.employee_a, self.employee_b):
            self.assertIn(wanted, by_emp)
        line_a = by_emp[self.employee_a]  # alpha
        line_b = by_emp[self.employee_b]  # beta
        self.assertTrue(line_a.name.startswith('[EMPL] '))
        for breadcrumb in (
            wo.display_name,
            self.employee_a.display_name,
        ):
            self.assertIn(breadcrumb, line_a.name)
        self.assertEqual(line_a.category, 'manufacturing_order')
        # 0.5h * 20 and 0.25h * 30 are negative costs
        self._assert_cost_pairs(
            line_a,
            (('amount', -10.0), ('unit_amount', 0.5)),
        )
        self._assert_cost_pairs(line_b, (('amount', -7.5),))
        plan_column = self.analytic_plan._column_name()  # dynamic
        self.assertEqual(
            line_a[plan_column], self.analytic_account
        )

    def test_employee_lines_removed_on_cancel(self):  # cancel
        mo = self._build_mo()
        wo = mo.workorder_ids
        self._log_timer(wo, self.employee_a, 30.0)
        wo._compute_duration()
        lines = wo.employee_analytic_account_line_ids  # entries
        self.assertEqual(1, len(lines))
        wo.action_cancel()
        self.assertFalse(lines.exists())  # gone

    def test_report_employee_operation_and_expected_costs(self):  # report
        mo = self._build_mo(2.0, extra_cost=3.0)  # setup
        wo = mo.workorder_ids
        self._log_timer(wo, self.employee_a, 30.0)
        mo.qty_producing = 2.0
        wo.cost_mode = 'actual'
        mo.button_mark_done()
        row = self._report_row(mo)
        self.assertEqual(1, len(row))
        # employee 10, unit 5; workcenter 30, operation 40, unit 20
        self._assert_cost_pairs(
            row,
            (
                ('employee_cost', 10.0),
                ('unit_employee_cost', 10.0 / 2.0),
                ('workcenter_cost', 30.0),
                ('operation_cost', 40.0),
                ('unit_operation_cost', 40.0 / 2.0),
                ('component_cost', 40.0),
                ('extra_cost', 6.0),
                ('total_cost', 86.0),
                ('unit_cost', 86.0 / 2.0),
            ),
        )
        # Component expected: 4 * 10 / 2 = 20
        self.assertAlmostEqual(
            row.expected_component_cost_unit, 20.0, places=2
        )
        # No capacity: BoM quantity 2 is the cycle base -> ceil(2/2)*30 = 30
        # Setup 5 + cleanup 5 + 30 = 40 min => 20 min/unit
        # wc 20/60*60=20; employee 20/60*40*1.5=20
        self.assertAlmostEqual(
            row.expected_workcenter_cost_unit, 20.0, places=2
        )
        self.assertAlmostEqual(
            row.expected_employee_cost_unit, 20.0, places=2
        )
        self.assertAlmostEqual(
            row.expected_operation_cost_unit, 40.0, places=2
        )
        # Total expected: 20 + 20 + 20 + 3 = 63
        self.assertAlmostEqual(
            row.expected_total_cost_unit, 63.0, places=2
        )
        groups = (
            self.env['mrp.report']._read_group(
                [('production_id', '=', mo.id)],
                ['product_id'],
                [
                    'unit_employee_cost:avg',
                    'unit_operation_cost:avg',
                    'qty_produced:sum',
                ],
            )
        )
        _p, unit_emp, unit_op, qty = groups[0]  # row
        self._assert_cost_pairs(
            {'qty': qty, 'unit_emp': unit_emp, 'unit_op': unit_op},
            (
                ('qty', 2.0),
                ('unit_emp', 5.0),
                ('unit_op', 20.0),
            ),
        )

    def test_expected_cost_estimated_mode_and_weighted_average(self):  # avg
        mo1 = self._build_mo(2.0, extra_cost=0.0)  # first
        wo1 = mo1.workorder_ids
        wo1.cost_mode = 'estimated'
        wo1.employee_costs_hour = 50.0  # rate
        wo1.duration_expected = 30.0
        mo1.qty_producing = 2.0
        mo1.button_mark_done()
        row1 = self._report_row(mo1)
        # snapshot 0.5h * 50 = 25
        self.assertAlmostEqual(25.0, row1.employee_cost, places=2)
        mo2 = self._build_mo(4.0, extra_cost=0.0)  # second
        wo2 = mo2.workorder_ids
        wo2.cost_mode = 'estimated'
        wo2.employee_costs_hour = 50.0  # rate
        wo2.duration_expected = 60.0
        mo2.qty_producing = 4.0
        mo2.button_mark_done()
        domain = [('production_id', 'in', [mo1.id, mo2.id])]
        rows = self.env['mrp.report'].search(domain)
        row2 = rows.filtered(
            lambda r: r.production_id == mo2
        )
        self.assertAlmostEqual(50.0, row2.employee_cost, places=2)
        groups = (
            self.env['mrp.report']._read_group(
                domain,
                ['product_id'],
                ['unit_employee_cost:avg', 'qty_produced:sum'],
            )
        )
        _p, unit_avg, qty = groups[0]
        expected = (
            row1.unit_employee_cost * 2.0
            + row2.unit_employee_cost * 4.0
        ) / 6.0
        self._assert_cost_pairs(
            {'qty': qty, 'unit_avg': unit_avg},
            (('qty', 6.0), ('unit_avg', expected)),
        )

    def test_employee_cost_snapshot_on_estimate_fallback(self):  # snapshot
        # timer employee_cost falls back to workcenter default rate
        mo = self._build_mo(1.0)
        wo = mo.workorder_ids
        timer = self._log_timer(wo, self.employee_a, 10.0)
        self.assertAlmostEqual(20.0, timer.employee_cost, places=2)

    def test_report_view_fields_present(self):  # fields
        names = (
            'employee_cost',
            'unit_employee_cost',
            'operation_cost',
            'unit_operation_cost',
            'expected_operation_cost_unit',
        )
        for fname in names:
            self.assertIn(fname, self.env['mrp.report']._fields)
        module = 'mrp_workorder_hr_account.'
        form_view = self.env.ref(module + 'mrp_report_form_view')
        pivot_view = self.env.ref(module + 'mrp_report_pivot_view')
        self.assertEqual(form_view.model, 'mrp.report')
        self.assertEqual(pivot_view.model, 'mrp.report')

    def test_a5_employee_cost_uses_workorder_duration(self):  # A5
        """A5: work-center cost follows the stored duration; employee cost sums the intervals."""
        workcenter = self.env['mrp.workcenter'].create({
            'name': 'A5 Labor Workcenter',
            'costs_hour': 100.0,
            'employee_costs_hour': 40.0,
            'time_efficiency': 100.0,
            'time_start': 0.0,
            'time_stop': 0.0,
        })
        product = self.env['product.product'].create({
            'name': 'A5 Labor Finished',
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
            'name': 'A5 Labor Operation',
            'bom_id': bom.id,
            'workcenter_id': workcenter.id,
            'time_cycle_manual': 30.0,
        })
        employee_c = self.env['hr.employee'].create({
            'name': 'Employee Charlie',
            'company_id': self.company.id,
            'hourly_cost': 25.0,
        })
        employee_d = self.env['hr.employee'].create({
            'name': 'Employee Delta',
            'company_id': self.company.id,
            'hourly_cost': 25.0,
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
        workorder.time_ids.unlink()
        timestamp = fields.Datetime.now().replace(microsecond=0)
        for employee in (employee_c, employee_d):
            self.env['mrp.workcenter.productivity'].create({
                'workorder_id': workorder.id,
                'workcenter_id': workcenter.id,
                'employee_id': employee.id,
                'loss_id': self.loss.id,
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
        row = self._report_row(mo)
        self.assertEqual(1, len(row))
        self._assert_cost_pairs(row, (
            ('duration', 60.0),
            ('unit_duration', 30.0),
            ('workcenter_cost', 100.0),
            ('unit_workcenter_cost', 50.0),
            ('employee_cost', 50.0),
            ('unit_employee_cost', 25.0),
            ('operation_cost', 150.0),
            ('unit_operation_cost', 75.0),
            ('component_cost', 40.0),
            ('total_cost', 190.0),
            ('unit_cost', 95.0),
        ))
        # Estimated mode: expected duration and the work order employee rate apply.
        workorder.write({
            'cost_mode': 'estimated',
            'duration_expected': 45.0,
            'employee_costs_hour': 50.0,
            'costs_hour': 0.0,
        })
        row = self._report_row(mo)
        self._assert_cost_pairs(row, (
            ('duration', 45.0),
            ('unit_duration', 22.5),
            ('workcenter_cost', 75.0),
            ('employee_cost', 37.5),
            ('operation_cost', 112.5),
            ('total_cost', 152.5),
            ('unit_cost', 76.25),
        ))

    def test_a6_expected_operation_cycle_capacity_fallback(self):  # A6
        """A6: expected cycle base falls back to the BoM quantity, then 1."""
        workcenter = self.env['mrp.workcenter'].create({
            'name': 'A6 Capacity Workcenter',
            'costs_hour': 60.0,
            'employee_costs_hour': 40.0,
            'time_efficiency': 100.0,
            'time_start': 5.0,
            'time_stop': 5.0,
        })
        product = self.env['product.product'].create({
            'name': 'A6 Capacity Finished',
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
            'name': 'A6 Capacity Operation',
            'bom_id': bom.id,
            'workcenter_id': workcenter.id,
            'time_mode': 'auto',
            'time_mode_batch': 10,
            'time_cycle_manual': 0.0,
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
            'product_qty': 4.0,
        })
        mo.action_confirm()
        workorder = mo.workorder_ids
        workorder.time_ids.unlink()
        timestamp = fields.Datetime.now().replace(microsecond=0)
        self.env['mrp.workcenter.productivity'].create({
            'workorder_id': workorder.id,
            'workcenter_id': workcenter.id,
            'loss_id': self.loss.id,
            'date_start': timestamp - timedelta(minutes=30),
            'date_end': timestamp,
            'company_id': self.company.id,
        })
        mo.qty_producing = 4.0
        mo.button_mark_done()
        self.assertAlmostEqual(30.0, workorder.duration, places=2)
        row = self._report_row(mo)
        # No capacity: cycle base is BoM quantity 2 -> 4 / 2 = 2 cycles of 30 min
        # Setup 5 + cleanup 5 + ceil(2/2) * 15 = 25 min -> 12.5 min/unit
        self.assertAlmostEqual(
            row.expected_workcenter_cost_unit, 12.5, places=2
        )
        # A non-zero product capacity keeps priority: capacity 4 -> 4 / 4 = 1 cycle
        product_capacity = self.env['mrp.workcenter.capacity'].create({
            'workcenter_id': workcenter.id,
            'product_id': product.id,
            'capacity': 4.0,
            'time_start': 5.0,
            'time_stop': 5.0,
        })
        row = self._report_row(mo)
        self.assertAlmostEqual(
            row.expected_workcenter_cost_unit, 20.0, places=2
        )
        # With a generic capacity present, the product-specific capacity still wins.
        generic_capacity = self.env['mrp.workcenter.capacity'].create({
            'workcenter_id': workcenter.id,
            'capacity': 2.0,
            'time_start': 5.0,
            'time_stop': 5.0,
        })
        row = self._report_row(mo)
        self.assertAlmostEqual(
            row.expected_workcenter_cost_unit, 20.0, places=2
        )
        # Zero quantity capacity: falls back to the BoM quantity.
        product_capacity.write({'capacity': 0.0})
        generic_capacity.write({'capacity': 0.0})
        row = self._report_row(mo)
        self.assertAlmostEqual(
            row.expected_workcenter_cost_unit, 12.5, places=2
        )
        # A zero BoM quantity is rejected by the mrp_bom_qty_positive constraint;
        # the report query still guards it and falls back to 1 as the cycle base
        # (no division by zero).
        self.env.cr.execute(
            'ALTER TABLE mrp_bom DROP CONSTRAINT IF EXISTS mrp_bom_qty_positive'
        )
        try:
            bom.write({'product_qty': 0.0})
            row = self._report_row(mo)
            self.assertAlmostEqual(
                row.expected_workcenter_cost_unit, 17.5, places=2
            )
        finally:
            bom.write({'product_qty': 2.0})
            self.env.flush_all()
            self.env.cr.execute(
                'ALTER TABLE mrp_bom ADD CONSTRAINT mrp_bom_qty_positive '
                'CHECK (product_qty > 0)'
            )
