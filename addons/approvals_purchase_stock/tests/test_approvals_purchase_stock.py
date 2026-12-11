# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestApprovalsPurchaseStock(TransactionCase):
    def test_multi_warehouse_rfq_routing_and_hide_location(self):
        company = self.env.company
        wh_one = self.env["stock.warehouse"].search([("company_id", "=", company.id)], limit=1)
        wh_two = self.env["stock.warehouse"].create(
            {"name": "East Distribution Hub E4", "code": "EDHE", "company_id": company.id}
        )
        vendor = self.env["res.partner"].create({"name": "Shared Stock Vendor E4"})
        prod = self.env["product.product"].create(
            {"name": "Thermal Label Roll E4", "purchase_ok": True}
        )
        supplier_model = self.env["product.supplierinfo"]
        supplier_model.create(
            {
                "partner_id": vendor.id,
                "product_tmpl_id": prod.product_tmpl_id.id,
                "price": 12.0,
                "company_id": company.id,
            }
        )
        cat = self.env.ref("approvals_purchase.approval_category_data_rfq")
        buyer = self.env["res.users"].create(
            {
                "name": "Multi WH Buyer E4",
                "login": "multi_wh_buyer_e4",
                "email": "multi_wh_buyer_e4@example.com",
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("approvals.group_approval_manager").id,
                            self.env.ref("purchase.group_purchase_user").id,
                            self.env.ref("stock.group_stock_multi_warehouses").id,
                        ]
                    )
                ],
            }
        )
        cat.write(
            {
                "has_location": "optional",
                "approval_minimum": 1,
                "manager_approval": False,
                "approver_ids": [
                    Command.clear(),
                    Command.create({"user_id": buyer.id, "required": True}),
                ],
            }
        )
        req = self.env["approval.request"].create(
            {
                "name": "Split WH",
                "category_id": cat.id,
                "request_owner_id": self.env.user.id,
                "product_line_ids": [
                    Command.create(
                        {
                            "product_id": prod.id,
                            "description": "Main WH",
                            "quantity": 4.0,
                            "warehouse_id": wh_one.id,
                        }
                    ),
                    Command.create(
                        {
                            "product_id": prod.id,
                            "description": "East WH",
                            "quantity": 6.0,
                            "warehouse_id": wh_two.id,
                        }
                    ),
                ],
            }
        )
        self.assertTrue(req.with_user(buyer).hide_location)
        req.action_confirm()
        req.with_user(buyer).action_approve()
        req.with_user(buyer).action_create_purchase_orders()
        orders = req.product_line_ids.mapped("purchase_order_line_id.order_id")
        self.assertEqual(len(orders), 2)
        self.assertEqual(
            set(orders.mapped("picking_type_id").ids), {wh_one.in_type_id.id, wh_two.in_type_id.id}
        )
