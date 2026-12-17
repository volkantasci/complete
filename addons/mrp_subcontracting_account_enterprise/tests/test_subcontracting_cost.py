# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestSubcontractingCost(TransactionCase):  # costing
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for xmlid in (
            'mrp.group_mrp_routings',
            'mrp.group_mrp_byproducts',
            'mrp.group_mrp_manager',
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
        cls.supplier_location = (
            cls.env.ref('stock.stock_location_suppliers')
        )
        cls.categ = (
            cls.env['product.category'].create({
                'name': 'Subcontracting Cost Category',
                'property_cost_method': 'fifo',
            })
        )
        cls.finished = (
            cls.env['product.product'].create({
                'name': 'Subcontracted Finished Good',
                'is_storable': True,
                'standard_price': 0.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.component = (
            cls.env['product.product'].create({
                'name': 'Subcontracted Component',
                'is_storable': True,
                'standard_price': 10.0,
                'categ_id': cls.categ.id,
            })
        )
        cls.subcontractor = (
            cls.env['res.partner'].create({
                'name': 'Subcontractor Partner',
            })
        )
        cls.bom = (
            cls.env['mrp.bom'].create({
                'product_tmpl_id': cls.finished.product_tmpl_id.id,
                'product_id': cls.finished.id,
                'product_qty': 2.0,
                'type': 'normal',
                'bom_line_ids': [
                    Command.create({
                        'product_id': cls.component.id,
                        'product_qty': 4.0,
                    }),
                ],
            })
        )

    def _build_subcontracted_mo(
        self, quantity=2.0, price_unit=12.5
    ):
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
                'subcontractor_id': self.subcontractor.id,
            })
        )
        mo.action_confirm()
        mo.qty_producing = quantity
        mo.button_mark_done()
        dest_move = (
            self.env['stock.move'].create({
                'product_id': self.finished.id,
                'product_uom_qty': quantity,
                'uom_id': self.finished.uom_id.id,
                'location_id': self.supplier_location.id,
                'location_dest_id': self.stock_location.id,
                'is_subcontract': True,
                'price_unit': price_unit,
            })
        )
        finished_moves = (
            mo.move_finished_ids.filtered(
                lambda move: (
                    move.state == 'done'
                    and move.product_id == self.finished
                )
            )
        )
        finished_moves.write({
            'move_dest_ids': [Command.link(dest_move.id)],
        })
        return mo, dest_move

    def test_subcontracting_cost_in_report(self):  # report
        mo, _dest = self._build_subcontracted_mo(
            2.0, price_unit=12.5
        )
        row = (
            self.env['mrp.report'].search(
                [('production_id', '=', mo.id)],
                limit=1,
            )
        )
        self.assertEqual(len(row), 1)
        expected = (
            ('subcontracting_cost', 25.0),
            ('component_cost', 40.0),
            ('total_cost', 65.0),
            ('unit_subcontracting_cost', 25.0 / 2.0),
            ('unit_cost', 65.0 / 2.0),
            ('byproduct_cost', 65.0 / 2.0),
        )
        for fname, value in expected:
            self.assertAlmostEqual(row[fname], value, places=2)

    def test_subcontracting_unit_weighted_average(self):  # average
        mo1, _ = self._build_subcontracted_mo(
            2.0, price_unit=10.0
        )
        mo2, _ = self._build_subcontracted_mo(
            4.0, price_unit=20.0
        )
        domain = [('production_id', 'in', [mo1.id, mo2.id])]
        rows = self.env['mrp.report'].search(domain)
        self.assertEqual(2, len(rows))
        groups = (
            self.env['mrp.report']._read_group(
                domain,
                ['product_id'],
                ['unit_subcontracting_cost:avg', 'qty_produced:sum'],
            )
        )
        _product, unit_avg, qty_sum = groups[0]  # row
        weighted_total = sum(
            r.unit_subcontracting_cost * r.qty_produced for r in rows
        )
        expected = weighted_total / 6.0
        for actual, wanted in (
            (qty_sum, 6.0),
            (unit_avg, expected),
        ):
            self.assertAlmostEqual(actual, wanted, places=2)

    def test_subcontracting_fields_views(self):  # fields
        module = 'mrp_subcontracting_account_enterprise.'
        pivot = self.env.ref(
            module + 'mrp_report_pivot_view_inherit_subcontracting'
        )
        form = self.env.ref(
            module + 'mrp_report_form_view_inherit_subcontracting'
        )
        self.assertEqual(pivot.model, 'mrp.report')
        self.assertEqual(form.model, 'mrp.report')
        for fname in ('unit_subcontracting_cost',):
            self.assertIn(fname, self.env['mrp.report']._fields)
        for fname in (
            'subcontracting_cost',
            'unit_subcontracting_cost',
        ):
            self.assertIn(fname, self.env['mrp.report']._fields)