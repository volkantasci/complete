# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleSubscriptionInstall(TransactionCase):
    def test_models_data_and_actions_loaded(self):
        for model_name in (
            "sale.subscription.plan",
            "sale.order.close.reason",
            "sale.order.log",
            "sale.subscription.report",
            "sale.order.log.report",
            "sale.subscription.close.reason.wizard",
            "sale.subscription.change.customer.wizard",
        ):
            self.assertIn(model_name, self.env)

        for xmlid in (
            "sale_subscription.plan_monthly",
            "sale_subscription.plan_yearly",
            "sale_subscription.close_reason_auto_close",
            "sale_subscription.sale_subscription_action",
            "sale_subscription.sale_order_log_growth_action",
            "sale_subscription.sale_subscription_report_cohort_action",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)
