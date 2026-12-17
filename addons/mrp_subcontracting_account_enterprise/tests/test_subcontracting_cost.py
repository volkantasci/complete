# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSubcontractingCost(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids += (
            cls.env.ref("mrp.group_mrp_routings")
            + cls.env.ref("mrp.group_mrp_byproducts")
            + cls.env.ref("mrp.group_mrp_manager")
        )
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.stock_location = cls.warehouse.lot_stock_id
        cls.supplier_location = cls.env.ref("stock.stock_location_suppliers")
        cls.categ = cls.env["product.category"].create({
            "name": "Subcontracting Cost Category",
            "property_cost_method": "fifo",
        })
        cls.finished = cls.env["product.product"].create({
            "name": "Subcontracted Finished Good",
            "is_storable": True,
            "standard_price": 0.0,
            "categ_id": cls.categ.id,
        })
        cls.component = cls.env["product.product"].create({
            "name": "Subcontracted Component",
            "is_storable": True,
            "standard_price": 10.0,
            "categ_id": cls.categ.id,
        })
        cls.subcontractor = cls.env["res.partner"].create({
            "name": "Subcontractor Partner",
        })
        cls.bom = cls.env["mrp.bom"].create({
            "product_tmpl_id": cls.finished.product_tmpl_id.id,
            "product_id": cls.finished.id,
            "product_qty": 2.0,
            "type": "normal",
            "bom_line_ids": [
                Command.create({"product_id": cls.component.id, "product_qty": 4.0}),
            ],
        })

    def _produce_with_subcontract(self, quantity=2.0, price_unit=12.5):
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
            "subcontractor_id": self.subcontractor.id,
        })
        mo.action_confirm()
        mo.qty_producing = quantity
        mo.button_mark_done()
        dest_move = self.env["stock.move"].create({
            "product_id": self.finished.id,
            "product_uom_qty": quantity,
            "uom_id": self.finished.uom_id.id,
            "location_id": self.supplier_location.id,
            "location_dest_id": self.stock_location.id,
            "is_subcontract": True,
            "price_unit": price_unit,
        })
        finished_moves = mo.move_finished_ids.filtered(
            lambda m: m.state == "done" and m.product_id == self.finished
        )
        finished_moves.write({"move_dest_ids": [Command.link(dest_move.id)]})
        return mo, dest_move

    def test_subcontracting_cost_in_report(self):
        mo, _dest = self._produce_with_subcontract(2.0, price_unit=12.5)
        row = self.env["mrp.report"].search([("production_id", "=", mo.id)], limit=1)
        self.assertEqual(len(row), 1)
        # 2 finished units * 12.5 = 25 subcontracting cost
        self.assertAlmostEqual(row.subcontracting_cost, 25.0, places=2)
        # component 40 + subcontract 25 = 65 total
        self.assertAlmostEqual(row.component_cost, 40.0, places=2)
        self.assertAlmostEqual(row.total_cost, 65.0, places=2)
        self.assertAlmostEqual(row.unit_subcontracting_cost, 25.0 / 2.0, places=2)
        self.assertAlmostEqual(row.unit_cost, 65.0 / 2.0, places=2)
        self.assertAlmostEqual(row.byproduct_cost, 65.0 / 2.0, places=2)

    def test_subcontracting_unit_weighted_average(self):
        mo1, _ = self._produce_with_subcontract(2.0, price_unit=10.0)
        mo2, _ = self._produce_with_subcontract(4.0, price_unit=20.0)
        rows = self.env["mrp.report"].search([("production_id", "in", [mo1.id, mo2.id])])
        self.assertEqual(len(rows), 2)
        groups = self.env["mrp.report"]._read_group(
            [("production_id", "in", [mo1.id, mo2.id])],
            ["product_id"],
            ["unit_subcontracting_cost:avg", "qty_produced:sum"],
        )
        _product, unit_avg, qty_sum = groups[0]
        expected = sum(r.unit_subcontracting_cost * r.qty_produced for r in rows) / 6.0
        self.assertAlmostEqual(qty_sum, 6.0, places=2)
        self.assertAlmostEqual(unit_avg, expected, places=2)

    def test_subcontracting_fields_views(self):
        pivot = self.env.ref(
            "mrp_subcontracting_account_enterprise.mrp_report_pivot_view_inherit_subcontracting"
        )
        form = self.env.ref(
            "mrp_subcontracting_account_enterprise.mrp_report_form_view_inherit_subcontracting"
        )
        self.assertEqual(pivot.model, "mrp.report")
        self.assertEqual(form.model, "mrp.report")
        for fname in ("unit_subcontracting_cost",):
            self.assertIn(fname, self.env["mrp.report"]._fields)
        for fname in ("subcontracting_cost", "unit_subcontracting_cost"):
            self.assertIn(fname, self.env["mrp.report"]._fields)
