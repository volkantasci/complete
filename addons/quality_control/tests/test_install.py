# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQualityControlApp(TransactionCase):
    """Verify quality_control replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "quality_control")], limit=1
        )
        self.assertTrue(module, "Module record quality_control must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_bundled_dependencies_and_models_are_active(self):
        expected_deps = [
            "quality_control_oca",
            "quality_control_stock_oca",
            "complete_operations_ai",
        ]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        expected_models = [
            "qc.inspection",
            "qc.inspection.line",
            "qc.test",
            "qc.trigger",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)
