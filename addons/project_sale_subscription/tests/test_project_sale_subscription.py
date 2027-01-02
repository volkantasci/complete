# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectSaleSubscription(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.plan = cls.env["sale.subscription.plan"].create(
            {
                "name": "Project Subscription Monthly",
                "billing_period_value": 1,
                "billing_period_unit": "month",
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Project Support Retainer",
                "type": "service",
                "recurring_invoice": True,
                "list_price": 100.0,
            }
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "Subscription Customer"}
        )
        cls.plan_analytic = cls.env["account.analytic.plan"].create(
            {"name": "Subscription Analytic Plan"}
        )
        cls.account = cls.env["account.analytic.account"].create(
            {"name": "Subscription Project Analytic", "plan_id": cls.plan_analytic.id}
        )
        cls.project = cls.env["project.project"].create(
            {"name": "Subscription Project", "account_id": cls.account.id}
        )

    def _subscription(self, project=None):
        values = {
            "partner_id": self.partner.id,
            "plan_id": self.plan.id,
            "is_subscription": True,
            "order_line": [
                Command.create(
                    {"product_id": self.product.id, "product_uom_qty": 1, "recurring_invoice": True}
                )
            ],
        }
        if project is not None:
            values["project_id"] = project.id
        return self.env["sale.order"].create(values)

    def test_project_subscription_count_and_action(self):
        sub = self._subscription(project=self.project)
        sub.action_confirm()
        self.assertTrue(sub.is_subscription)
        self.assertEqual(self.project.subscription_count, 1)
        action = self.project.action_view_subscriptions()
        self.assertEqual(action["res_model"], "sale.order")
        self.assertEqual(action["domain"], [("id", "in", [sub.id])])
        self.assertEqual(action["context"]["from_project"], self.project.id)

    def test_analytic_account_subscription_count(self):
        sub = self._subscription(project=self.project)
        self.assertEqual(self.account.subscription_count, 1)
        self.assertEqual(self.account.action_view_subscriptions()["res_model"], "sale.order")
        self.assertEqual(sub.project_ids.filtered(lambda p: p == self.project), self.project)

    def test_plain_order_not_counted(self):
        # A non-subscription order pointing at the project must not be counted.
        product = self.env["product.product"].create(
            {"name": "One-off Service", "type": "service", "list_price": 50.0}
        )
        self.env["sale.order"].create(
            {
                "partner_id": self.partner.id,
                "project_id": self.project.id,
                "order_line": [Command.create({"product_id": product.id, "product_uom_qty": 1})],
            }
        )
        self.assertEqual(self.project.subscription_count, 0)
        self.assertEqual(self.account.subscription_count, 0)

    def test_subscription_analytic_distribution_link(self):
        sub = self._subscription()
        sub.order_line.write({"analytic_distribution": {str(self.account.id): 100}})
        self.assertEqual(self.project.subscription_count, 1)
        self.assertEqual(self.account.subscription_count, 1)

    def test_smart_button_views_present(self):
        project_form = self.env["project.project"].get_view(
            self.env.ref("project.edit_project").id, "form"
        )["arch"]
        self.assertIn("action_view_subscriptions", project_form)
        self.assertIn("subscription_count", project_form)
        analytic_form = self.env["account.analytic.account"].get_view(
            self.env.ref("analytic.view_account_analytic_account_form").id, "form"
        )["arch"]
        self.assertIn("action_view_subscriptions", analytic_form)