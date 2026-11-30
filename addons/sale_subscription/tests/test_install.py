# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleSubscriptionApp(TransactionCase):
    """Verify sale_subscription replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "sale_subscription")], limit=1
        )
        self.assertTrue(module, "Module record sale_subscription must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_bundled_dependencies_and_models_are_active(self):
        expected_deps = [
            "subscription_oca",
            "subscription_oca_rating",
            "complete_growth_ai",
        ]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        expected_models = [
            "sale.subscription",
            "sale.subscription.line",
            "sale.subscription.template",
            "sale.subscription.stage",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)
