# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeFleet(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.product = cls.env["product.product"].create(
            {"name": "Fleet Pallet Crate", "type": "consu", "is_storable": True}
        )

    def _make_picking(self, ptype):
        return self.env["stock.picking"].create(
            {
                "location_dest_id": ptype.default_location_dest_id.id,
                "location_id": ptype.default_location_src_id.id,
                "picking_type_id": ptype.id,
            }
        )

    def test_a2_outgoing_only_cmr_dispatch(self):
        out_pick = self._make_picking(self.warehouse.out_type_id)
        in_pick = self._make_picking(self.warehouse.in_type_id)
        int_pick = self._make_picking(self.warehouse.int_type_id)

        out_act = out_pick.action_print_cmr()
        cmr_report = self.env.ref("stock_fleet.action_report_cmr").report_name
        self.assertEqual(out_act.get("report_name"), cmr_report)
        self.assertEqual(out_act.get("type"), "ir.actions.report")
        self.assertTrue(out_act.get("close_on_report_download"))

        out_actions = out_pick._get_stock_barcode_data()["data"]["picking"]["print_actions"]
        in_actions = in_pick._get_stock_barcode_data()["data"]["picking"]["print_actions"]
        int_actions = int_pick._get_stock_barcode_data()["data"]["picking"]["print_actions"]
        out_keys = [b["key"] for b in out_actions]
        in_keys = [b["key"] for b in in_actions]
        int_keys = [b["key"] for b in int_actions]
        self.assertIn("cmr", out_keys)
        self.assertNotIn("cmr", in_keys)
        self.assertNotIn("cmr", int_keys)

        batch_out = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [(4, out_pick.id)],
                "picking_type_id": self.warehouse.out_type_id.id,
            }
        )
        batch_act = batch_out.action_print_cmr_batch()
        self.assertEqual(
            batch_act.get("report_name"),
            self.env.ref("stock_fleet.action_report_cmr_batch").report_name,
        )
        batch_actions = batch_out._get_stock_barcode_data()["data"]["picking"]["print_actions"]
        batch_keys = [b["key"] for b in batch_actions]
        self.assertIn("cmr_batch", batch_keys)

        batch_in = self.env["stock.picking.batch"].create(
            {
                "picking_ids": [(4, in_pick.id)],
                "picking_type_id": self.warehouse.in_type_id.id,
            }
        )
        batch_in_keys = [
            b["key"] for b in batch_in._get_stock_barcode_data()["data"]["picking"]["print_actions"]
        ]
        self.assertNotIn("cmr_batch", batch_in_keys)
