# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestApprovalsPurchase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.vendor_a = cls.env["res.partner"].create({"name": "Vendor Alpha E4"})
        cls.vendor_b = cls.env["res.partner"].create({"name": "Vendor Beta E4"})
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.uom_dozen = cls.env.ref("uom.product_uom_dozen")
        cls.category = cls.env.ref("approvals_purchase.approval_category_data_rfq")
        cls.category.write({"approval_minimum": 1, "manager_approval": False})
        cls.approver = cls.env["res.users"].create(
            {
                "name": "Purchase Approver E4",
                "login": "purchase_approver_e4",
                "email": "purchase_approver_e4@example.com",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("approvals.group_approval_manager").id,
                            cls.env.ref("purchase.group_purchase_user").id,
                        ]
                    )
                ],
            }
        )
        cls.category.write(
            {
                "approver_ids": [
                    Command.clear(),
                    Command.create({"user_id": cls.approver.id, "required": True}),
                ]
            }
        )
        cls.prod_unit = cls.env["product.product"].create(
            {
                "name": "Mechanical Keyboard E4",
                "purchase_ok": True,
                "uom_id": cls.uom_unit.id,
            }
        )
        cls.env["product.supplierinfo"].create(
            {
                "partner_id": cls.vendor_a.id,
                "product_tmpl_id": cls.prod_unit.product_tmpl_id.id,
                "min_qty": 10.0,
                "price": 85.0,
                "company_id": cls.company.id,
            }
        )
        cls.prod_dozen = cls.env["product.product"].create(
            {
                "name": "Ethernet Patch Cable E4",
                "purchase_ok": True,
                "uom_id": cls.uom_unit.id,
            }
        )
        cls.env["product.supplierinfo"].create(
            {
                "partner_id": cls.vendor_b.id,
                "product_tmpl_id": cls.prod_dozen.product_tmpl_id.id,
                "min_qty": 1.0,
                "price": 60.0,
                "uom_id": cls.uom_dozen.id,
                "company_id": cls.company.id,
            }
        )
        cls.prod_no_vendor = cls.env["product.product"].create(
            {
                "name": "Orphan Sensor E4",
                "purchase_ok": True,
                "uom_id": cls.uom_unit.id,
            }
        )

    def _new_approved_request(self, lines):
        req = self.env["approval.request"].create(
            {
                "name": "Temp E4",
                "category_id": self.category.id,
                "request_owner_id": self.env.user.id,
                "product_line_ids": [Command.create(vals) for vals in lines],
            }
        )
        req.action_confirm()
        req.with_user(self.approver).action_approve()
        return req

    def test_01_category_locks_and_validations(self):
        cat = self.env["approval.category"].create({"name": "RFQ Cat E4", "create_rfq": True})
        self.assertEqual(cat.has_product, "required")
        self.assertEqual(cat.has_quantity, "required")
        self.assertTrue(self.category.automated_sequence)
        self.assertEqual(self.category.sequence_code, "APPR")

        empty_req = self.env["approval.request"].create(
            {"name": "Empty", "category_id": self.category.id, "request_owner_id": self.env.user.id}
        )
        with self.assertRaises(UserError):
            empty_req.action_confirm()

        no_prod_req = self.env["approval.request"].create(
            {
                "name": "No Prod",
                "category_id": self.category.id,
                "request_owner_id": self.env.user.id,
                "product_line_ids": [Command.create({"description": "Misc", "quantity": 2.0})],
            }
        )
        no_prod_req.action_confirm()
        with self.assertRaises(UserError):
            no_prod_req.with_user(self.approver).action_approve()

        missing_vendor_req = self._new_approved_request(
            [{"product_id": self.prod_no_vendor.id, "description": "Sensor", "quantity": 1.0}]
        )
        self.assertTrue(missing_vendor_req.product_line_ids.has_no_seller)
        with self.assertRaisesRegex(UserError, "Orphan Sensor E4"):
            missing_vendor_req.with_user(self.approver).action_create_purchase_orders()

    def test_02_rfq_creation_uom_consolidation_and_idempotency(self):
        # Fallback picks vendor_a even when qty=2 < min_qty=10
        req1 = self._new_approved_request(
            [
                {
                    "product_id": self.prod_unit.id,
                    "description": "Keyboards",
                    "quantity": 2.0,
                    "product_uom_id": self.uom_unit.id,
                },
                {
                    "product_id": self.prod_dozen.id,
                    "description": "Cables",
                    "quantity": 24.0,
                    "product_uom_id": self.uom_unit.id,
                },
            ]
        )
        req1.with_user(self.approver).action_create_purchase_orders()
        self.assertEqual(req1.purchase_order_count, 2)
        orders = req1.product_line_ids.mapped("purchase_order_line_id.order_id")
        po_a = orders.filtered(lambda o: o.partner_id == self.vendor_a)
        po_b = orders.filtered(lambda o: o.partner_id == self.vendor_b)
        self.assertEqual(po_a.order_line.product_qty, 2.0)
        self.assertEqual(po_b.order_line.uom_id, self.uom_dozen)
        self.assertEqual(po_b.order_line.product_qty, 2.0)

        # Repeated invocation is a safe no-op
        req1.with_user(self.approver).action_create_purchase_orders()
        self.assertEqual(po_a.order_line.product_qty, 2.0)

        # Second request merges into existing draft RFQ for vendor_a
        req2 = self._new_approved_request(
            [
                {
                    "product_id": self.prod_unit.id,
                    "description": "More Keyboards",
                    "quantity": 3.0,
                    "product_uom_id": self.uom_unit.id,
                }
            ]
        )
        req2.with_user(self.approver).action_create_purchase_orders()
        self.assertEqual(req2.product_line_ids.purchase_order_line_id.order_id, po_a)
        self.assertEqual(po_a.order_line.product_qty, 5.0)
        self.assertIn(req1.name, po_a.origin)
        self.assertIn(req2.name, po_a.origin)

        # State change posts chatter audit note on linked approval request
        msg_before = len(req1.message_ids)
        po_b.button_confirm()
        self.assertGreater(len(req1.message_ids), msg_before)
        self.assertTrue(any(po_b.name in (m.body or "") for m in req1.message_ids))

        # Cancel req1: decrement shared draft po_a (5 -> 3), warn on confirmed po_b
        req1.action_cancel()
        self.assertTrue(po_a.exists())
        self.assertEqual(po_a.order_line.product_qty, 3.0)
        self.assertFalse(req1.product_line_ids.mapped("purchase_order_line_id"))
        self.assertEqual(po_b.state, "purchase")
        self.assertTrue(po_b.activity_ids)

        # Canceling req2 empties and deletes draft po_a
        req2.action_cancel()
        self.assertFalse(po_a.exists())

        # Partner default category cleared with context marker
        self.assertFalse(
            self.env["res.partner"]
            .with_context(unset_res_partner_category_id=True)
            ._default_category()
        )
