# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeSubcontracting(TransactionCase):
    def test_a7_subcontract_flag_lot_resolution_details_and_split(self):
        company = self.env.company
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        subcontractor = self.env["res.partner"].create({"name": "Subcontract Forge Ltd."})
        raw_part = self.env["product.product"].create(
            {"is_storable": True, "name": "Raw Titanium Blank", "type": "consu"}
        )
        sub_prod = self.env["product.product"].create(
            {
                "is_storable": True,
                "name": "Machined Rotor",
                "tracking": "lot",
                "type": "consu",
            }
        )
        self.env["mrp.bom"].create(
            {
                "bom_line_ids": [Command.create({"product_id": raw_part.id, "product_qty": 1.0})],
                "company_id": company.id,
                "product_qty": 1.0,
                "product_tmpl_id": sub_prod.product_tmpl_id.id,
                "subcontractor_ids": [Command.set([subcontractor.id])],
                "type": "subcontract",
            }
        )
        sub_loc = subcontractor.property_stock_subcontractor
        self.env["stock.quant"]._update_available_quantity(raw_part, sub_loc, 20.0)
        receipt = self.env["stock.picking"].create(
            {
                "company_id": company.id,
                "location_dest_id": warehouse.lot_stock_id.id,
                "location_id": subcontractor.property_stock_supplier.id,
                "move_ids": [
                    Command.create(
                        {
                            "location_dest_id": warehouse.lot_stock_id.id,
                            "location_id": subcontractor.property_stock_supplier.id,
                            "product_id": sub_prod.id,
                            "product_uom_qty": 4.0,
                            "uom_id": sub_prod.uom_id.id,
                        }
                    )
                ],
                "partner_id": subcontractor.id,
                "picking_type_id": warehouse.in_type_id.id,
            }
        )
        receipt.action_confirm()
        move = receipt.move_ids[:1]
        self.assertTrue(move.is_subcontract)
        orig_mos = move._get_subcontract_production()
        self.assertEqual(len(orig_mos), 1)

        line = move.move_line_ids[:1]
        self.assertTrue(line.is_subcontract_stock_barcode)
        self.assertFalse(line.hide_lot)
        self.assertTrue(line.hide_lot_name)

        payload_line = receipt._get_stock_barcode_data()["data"]["lines"][0]
        self.assertTrue(payload_line["is_subcontract_stock_barcode"])
        self.assertTrue(payload_line["hide_lot_name"])

        line.write({"lot_name": "SUB-LOT-101", "picked": True, "quantity": 2.0})
        self.assertEqual(line.lot_id.name, "SUB-LOT-101")
        self.assertEqual(line.lot_id.company_id, company)
        self.assertFalse(line.lot_name)

        details_act = move.action_show_subcontract_details()
        self.assertEqual(details_act["res_model"], "mrp.production")

        created_siblings = move.split_uncompleted_moves()
        self.assertTrue(created_siblings)
        post_mos = (move | created_siblings)._get_subcontract_production().exists()
        self.assertTrue(post_mos)
        self.assertNotIn("cancel", post_mos.mapped("state"))
        self.assertIn("SUB-LOT-101", post_mos.mapped("lot_producing_ids.name"))
