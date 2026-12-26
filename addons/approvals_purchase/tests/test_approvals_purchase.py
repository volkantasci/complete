# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command, fields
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
                    "description": "Keyboards",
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

    # ------------------------------------------------------------------
    # A16 / A17 — RFQ line descriptions and name-aware consolidation
    # ------------------------------------------------------------------
    def _setup_language_product(self):
        self.env["res.lang"]._activate_lang("fr_FR")
        product = self.env["product.product"].create({
            "name": "Bilingual Desk Lamp A16",
            "purchase_ok": True,
            "uom_id": self.uom_unit.id,
        })
        product.with_context(lang="en_US").description_purchase = "English purchase text"
        product.with_context(lang="fr_FR").description_purchase = "Texte achat francais"
        self.env["product.supplierinfo"].create({
            "partner_id": self.vendor_a.id,
            "product_tmpl_id": product.product_tmpl_id.id,
            "min_qty": 1.0,
            "price": 42.0,
            "company_id": self.company.id,
        })
        requester = self.env["res.users"].create({
            "name": "English Requester A16",
            "login": "approvals_requester_en_a16",
            "email": "requester_a16@example.com",
            "lang": "en_US",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        french_buyer = self.env["res.users"].create({
            "name": "French Buyer A16",
            "login": "approvals_buyer_fr_a16",
            "email": "buyer_a16@example.com",
            "lang": "fr_FR",
            "group_ids": [
                Command.set([
                    self.env.ref("base.group_user").id,
                    self.env.ref("purchase.group_purchase_user").id,
                    self.env.ref("approvals.group_approval_user").id,
                ])
            ],
        })
        self.vendor_a.lang = "fr_FR"
        return product, requester, french_buyer

    def _approved_request_as(self, lines, requester):
        req = self.env["approval.request"].with_user(requester).create({
            "name": "Lang Request A16",
            "category_id": self.category.id,
            "request_owner_id": requester.id,
            "product_line_ids": [Command.create(vals) for vals in lines],
        })
        req.action_confirm()
        req.with_user(self.approver).action_approve()
        return req

    def test_a16_rfq_line_description_languages_and_empty_vendor_text(self):
        product, requester, french_buyer = self._setup_language_product()
        req = self._approved_request_as(
            [
                {
                    "product_id": product.id,
                    "description": "English purchase text",
                    "quantity": 2.0,
                    "product_uom_id": self.uom_unit.id,
                },
                {
                    "product_id": product.id,
                    "description": "Custom engraving note",
                    "quantity": 3.0,
                    "product_uom_id": self.uom_unit.id,
                },
            ],
            requester,
        )
        req.with_user(french_buyer).action_create_purchase_orders()
        buyer_req = req.with_user(french_buyer)
        names = sorted(buyer_req.product_line_ids.mapped("purchase_order_line_id.name"))
        self.assertEqual(names, ["Custom engraving note", "Texte achat francais"])
        pos = buyer_req.product_line_ids.mapped("purchase_order_line_id.order_id")
        self.assertEqual(len(pos), 1)
        self.assertEqual(pos.partner_id, self.vendor_a)
        self.assertEqual(sorted(pos.order_line.mapped("product_qty")), [2.0, 3.0])

        # Empty vendor-language purchase text leaves an untouched line unnamed.
        product_blank = self.env["product.product"].create({
            "name": "Unnamed Purchase Item A16",
            "purchase_ok": True,
            "uom_id": self.uom_unit.id,
        })
        self.env["product.supplierinfo"].create({
            "partner_id": self.vendor_a.id,
            "product_tmpl_id": product_blank.product_tmpl_id.id,
            "min_qty": 1.0,
            "price": 12.0,
            "company_id": self.company.id,
        })
        req2 = self._approved_request_as(
            [{
                "product_id": product_blank.id,
                "description": product_blank.display_name,
                "quantity": 1.0,
                "product_uom_id": self.uom_unit.id,
            }],
            requester,
        )
        req2.with_user(french_buyer).action_create_purchase_orders()
        self.assertFalse(
            req2.with_user(french_buyer).product_line_ids.purchase_order_line_id.name
        )

        # A vendor with no language falls back to the environment language.
        self.vendor_a.lang = False
        env_lang = self.env.lang or "en_US"
        env_description = product.with_context(lang=env_lang).description_purchase
        req3 = self._approved_request_as(
            [{
                "product_id": product.id,
                "description": "English purchase text",
                "quantity": 1.0,
                "product_uom_id": self.uom_unit.id,
            }],
            requester,
        )
        req3.with_user(french_buyer).action_create_purchase_orders()
        self.assertEqual(
            req3.with_user(french_buyer).product_line_ids.purchase_order_line_id.name,
            env_description,
        )

    def test_a17_description_splits_rfq_lines_during_consolidation(self):
        product, requester, french_buyer = self._setup_language_product()
        # Existing draft RFQ with a French-named line for the same product/UoM.
        existing_po = self.env["purchase.order"].with_user(french_buyer).create({
            "partner_id": self.vendor_a.id,
            "company_id": self.company.id,
        })
        existing_line = self.env["purchase.order.line"].with_user(french_buyer).create({
            "order_id": existing_po.id,
            "product_id": product.id,
            "name": "Texte achat francais",
            "product_qty": 4.0,
            "price_unit": 42.0,
            "uom_id": self.uom_unit.id,
            "date_planned": fields.Datetime.now(),
        })
        req = self._approved_request_as(
            [
                {
                    "product_id": product.id,
                    "description": "English purchase text",
                    "quantity": 2.0,
                    "product_uom_id": self.uom_unit.id,
                },
                {
                    "product_id": product.id,
                    "description": "Custom engraving note",
                    "quantity": 3.0,
                    "product_uom_id": self.uom_unit.id,
                },
            ],
            requester,
        )
        req.with_user(french_buyer).action_create_purchase_orders()
        lines = existing_po.order_line.filtered(lambda ln: not ln.display_type)
        self.assertEqual(len(lines), 2)
        french_line = lines.filtered(lambda ln: ln.name == "Texte achat francais")
        custom_line = lines.filtered(lambda ln: ln.name == "Custom engraving note")
        self.assertEqual(french_line, existing_line)
        self.assertEqual(french_line.product_qty, 6.0)
        self.assertEqual(custom_line.product_qty, 3.0)
        self.assertIn(req.name, existing_po.origin)
