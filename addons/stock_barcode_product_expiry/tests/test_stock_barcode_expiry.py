# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeProductExpiry(TransactionCase):
    def test_a8_expiry_serialization_save_and_gs1_decoding(self):
        company = self.env.company
        warehouse = self.env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        perishable = self.env["product.product"].create(
            {
                "barcode": "08901005000012",
                "expiration_time": 30,
                "is_storable": True,
                "name": "Cold Reagent Pack",
                "tracking": "lot",
                "type": "consu",
                "use_expiration_date": True,
                "use_time": 10,
            }
        )
        future_dt = datetime(2027, 6, 15, 12, 0, 0)
        past_dt = fields.Datetime.now() - timedelta(days=20)
        lot_ok = self.env["stock.lot"].create(
            {
                "company_id": company.id,
                "expiration_date": future_dt,
                "name": "LOT-OK-2027",
                "product_id": perishable.id,
            }
        )
        lot_old = self.env["stock.lot"].create(
            {
                "company_id": company.id,
                "expiration_date": past_dt,
                "name": "LOT-EXPIRED",
                "product_id": perishable.id,
            }
        )
        prod_fields = self.env["product.product"]._get_fields_stock_barcode()
        self.assertIn("use_expiration_date", prod_fields)
        self.assertIn("expiration_date", self.env["stock.lot"]._get_fields_stock_barcode())

        self.env["stock.quant"]._update_available_quantity(
            perishable, warehouse.lot_stock_id, 5.0, lot_id=lot_old
        )
        quant_rows = self.env["stock.quant"].search(
            [("product_id", "=", perishable.id), ("lot_id", "=", lot_old.id)]
        )._cb_serialize_quants()
        self.assertTrue(quant_rows[0]["use_expiration_date"])
        self.assertTrue(quant_rows[0]["is_expired"])

        receipt = self.env["stock.picking"].create(
            {
                "location_dest_id": warehouse.lot_stock_id.id,
                "location_id": warehouse.in_type_id.default_location_src_id.id,
                "move_ids": [
                    Command.create(
                        {
                            "location_dest_id": warehouse.lot_stock_id.id,
                            "location_id": warehouse.in_type_id.default_location_src_id.id,
                            "product_id": perishable.id,
                            "product_uom_qty": 2.0,
                            "uom_id": perishable.uom_id.id,
                        }
                    )
                ],
                "picking_type_id": warehouse.in_type_id.id,
            }
        )
        receipt.action_confirm()
        ml = receipt.move_line_ids[:1]
        ml.write({"lot_id": lot_ok.id, "picked": True, "quantity": 1.0})
        serialized = receipt._get_stock_barcode_data()["data"]["lines"][0]
        self.assertEqual(serialized["expiration_date"], "2027-06-15 12:00:00")
        self.assertEqual(serialized["use_time"], 10)
        self.assertFalse(serialized["is_expired"])

        receipt.cb_save_line(
            {
                "expiration_date": "2027-09-01T12:00",
                "lot_name": "LOT-NEW-EXP",
                "product_id": perishable.id,
                "qty_done": 1.0,
            }
        )
        new_lot = self.env["stock.lot"].search([("name", "=", "LOT-NEW-EXP")], limit=1)
        self.assertTrue(new_lot)
        self.assertEqual(fields.Datetime.to_string(new_lot.expiration_date), "2027-09-01 12:00:00")

        picking_utc = self.env["stock.picking"].with_context(tz="UTC")
        parsed_17 = picking_utc.parse_gs1_expiry_barcode("01089010050000121727082010BATCH17")
        self.assertTrue(parsed_17["matched"])
        self.assertEqual(parsed_17["product_id"], perishable.id)
        self.assertEqual(parsed_17["lot_name"], "BATCH17")
        self.assertEqual(parsed_17["expiration_date"], "2027-08-20 12:00:00")

        parsed_15 = picking_utc.parse_gs1_expiry_barcode("01089010050000121527081010BATCH15")
        self.assertTrue(parsed_15["matched"])
        self.assertEqual(parsed_15["use_date"], "2027-08-10 12:00:00")
        self.assertEqual(parsed_15["expiration_date"], "2027-08-20 12:00:00")
