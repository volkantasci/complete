# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestKnowledgeApp(TransactionCase):
    """Verify knowledge installs as a clean standalone AGPL-3 application."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search([("name", "=", "knowledge")], limit=1)
        self.assertTrue(module, "Module record knowledge must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_dependencies_and_models_are_active(self):
        expected_deps = [
            "web",
            "mail",
            "portal",
            "digest",
            "html_editor",
            "web_hierarchy",
            "web_unsplash",
        ]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        expected_models = [
            "knowledge.article",
            "knowledge.article.member",
            "knowledge.article.favorite",
            "knowledge.article.stage",
            "knowledge.article.thread",
            "knowledge.cover",
            "knowledge.article.template.category",
            "knowledge.invite",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)
