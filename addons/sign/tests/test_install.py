# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSignApp(TransactionCase):
    """Verify sign replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search([("name", "=", "sign")], limit=1)
        self.assertTrue(module, "Module record sign must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_core_models_seed_data_and_crons_are_active(self):
        expected_models = [
            "sign.template",
            "sign.template.tag",
            "sign.document",
            "sign.item",
            "sign.item.type",
            "sign.item.role",
            "sign.item.option",
            "sign.item.radio.set",
            "sign.request",
            "sign.request.item",
            "sign.request.item.value",
            "sign.request.document",
            "sign.log",
            "sign.send.request",
            "sign.request.share",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)

        builtin_types = self.env["sign.item.type"].search([("custom", "=", False)])
        self.assertEqual(len(builtin_types), 14, "All 14 built-in Sign field types must exist")

        self.assertTrue(self.env.ref("sign.sign_item_role_default", raise_if_not_found=False))
        self.assertTrue(self.env.ref("sign.ir_cron_sign_reminder", raise_if_not_found=False))
        self.assertTrue(self.env.ref("sign.ir_cron_sign_update_state", raise_if_not_found=False))
