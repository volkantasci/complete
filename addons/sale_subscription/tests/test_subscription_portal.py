# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestSaleSubscriptionPortal(HttpCase):
    def test_portal_subscriptions_list_and_self_service(self):
        portal_user = self.env.ref("base.user_portal", raise_if_not_found=False)
        if not portal_user:
            portal_user = self.env["res.users"].create(
                {
                    "name": "Portal Sub Tester",
                    "login": "portal_sub_tester",
                    "password": "portal_sub_tester",
                    "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
                }
            )
        plan = self.env.ref("sale_subscription.plan_monthly")
        plan.write({"pausable_by_user": True, "user_closable": True})
        product = self.env["product.product"].create(
            {
                "name": "Portal Monitoring Plan",
                "type": "service",
                "recurring_invoice": True,
                "list_price": 80.0,
            }
        )
        sub = self.env["sale.order"].create(
            {
                "partner_id": portal_user.partner_id.id,
                "plan_id": plan.id,
                "is_subscription": True,
                "order_line": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 80.0,
                            "recurring_invoice": True,
                        }
                    )
                ],
            }
        )
        sub.action_confirm()
        sub.message_subscribe(partner_ids=[portal_user.partner_id.id])

        self.authenticate(portal_user.login, portal_user.login)
        resp_list = self.url_open("/my/subscriptions")
        self.assertEqual(resp_list.status_code, 200)
        self.assertIn(sub.name.encode(), resp_list.content)

        resp_detail = self.url_open(f"/my/subscriptions/{sub.id}")
        self.assertEqual(resp_detail.status_code, 200)
        self.assertIn(b"Portal Monitoring Plan", resp_detail.content)
