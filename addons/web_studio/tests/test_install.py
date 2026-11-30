# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebStudioApp(TransactionCase):
    """Verify web_studio replaces the CE upsell stub with Complete's AGPL-3 Studio."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search([("name", "=", "web_studio")], limit=1)
        self.assertTrue(module, "Module record web_studio must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_core_studio_models_and_virtual_module_active(self):
        expected_models = [
            "studio.mixin",
            "studio.approval.rule",
            "studio.approval.rule.approver",
            "studio.approval.entry",
            "studio.approval.request",
            "studio.approval.rule.delegate",
            "studio.export.model",
            "studio.export.wizard",
            "studio.export.wizard.data",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing Studio model {model_name}")

        studio_mod = self.env["ir.module.module"].get_studio_module()
        self.assertEqual(studio_mod.name, "studio_customization")
        self.assertEqual(studio_mod.state, "installed")
        self.assertTrue(studio_mod.imported)
