# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Wave R1 batch 046 expiry barcode bridge delta tests (R32, A27)."""

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockBarcodeExpiryR1Delta(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.perishable = cls.env["product.product"].create({
            "name": "R1 Expiring Reagent",
            "is_storable": True,
            "tracking": "lot",
            "type": "consu",
            "use_expiration_date": True,
        })

    def _expired_lot(self):
        past = fields.Datetime.now() - timedelta(days=10)
        return self.env["stock.lot"].create({
            "company_id": self.company.id,
            "expiration_date": past,
            "name": "R1-LOT-EXPIRED",
            "product_id": self.perishable.id,
        })

    # ------------------------------------------------------------------
    # A27 - Expiry confirmation for barcode users (R32)
    # ------------------------------------------------------------------

    def test_a27_expiry_confirmation_dialog_for_barcode_users(self):
        lot = self._expired_lot()
        # A barcode-only user (no Inventory User group) can create the dialog.
        barcode_only = self.env["res.users"].create({
            "name": "R1 Barcode Expiry User",
            "login": "r1_barcode_expiry",
            "password": "r1_barcode_expiry",
            "group_ids": [
                Command.set([
                    self.env.ref("base.group_user").id,
                    self.env.ref("stock_barcode.group_barcode_user").id,
                ])
            ],
        })
        self.assertFalse(barcode_only.has_group("stock.group_stock_user"))
        self.assertTrue(barcode_only.has_group("stock_barcode.group_barcode_user"))

        wizard = (
            self.env["expiry.picking.confirmation"]
            .with_user(barcode_only)
            .create({"lot_ids": [Command.set(lot.ids)]})
        )
        self.assertTrue(wizard)
        self.assertEqual(wizard.lot_ids, lot)

        # A user without barcode or inventory rights still gets the access error.
        plain_user = self.env["res.users"].create({
            "name": "R1 Plain User",
            "login": "r1_plain_user",
            "password": "r1_plain_user",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        self.assertFalse(plain_user.has_group("stock_barcode.group_barcode_user"))
        self.assertFalse(plain_user.has_group("stock.group_stock_user"))
        with self.assertRaises(AccessError):
            (
                self.env["expiry.picking.confirmation"]
                .with_user(plain_user)
                .create({"lot_ids": [Command.set(lot.ids)]})
            )

    def test_a27_expiry_confirmation_opens_without_access_error(self):
        # Confirming an expired lot receipt as a barcode-only user opens the dialog.
        lot = self._expired_lot()
        barcode_only = self.env["res.users"].create({
            "name": "R1 Barcode Receipt User",
            "login": "r1_barcode_receipt",
            "password": "r1_barcode_receipt",
            "group_ids": [
                Command.set([
                    self.env.ref("base.group_user").id,
                    self.env.ref("stock_barcode.group_barcode_user").id,
                ])
            ],
        })
        receipt = self.env["stock.picking"].create({
            "location_dest_id": self.warehouse.lot_stock_id.id,
            "location_id": self.warehouse.in_type_id.default_location_src_id.id,
            "move_ids": [
                Command.create({
                    "location_dest_id": self.warehouse.lot_stock_id.id,
                    "location_id": self.warehouse.in_type_id.default_location_src_id.id,
                    "product_id": self.perishable.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.perishable.uom_id.id,
                })
            ],
            "picking_type_id": self.warehouse.in_type_id.id,
        })
        receipt.action_confirm()
        line = receipt.move_line_ids[:1]
        line.write({"lot_id": lot.id, "picked": True, "quantity": 1.0})
        res = receipt.with_user(barcode_only).with_context(skip_expired=False).button_validate()
        self.assertIsInstance(res, dict)
        self.assertEqual(res.get("res_model"), "expiry.picking.confirmation")
