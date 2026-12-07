# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHrAppraisalApp(TransactionCase):
    """Verify hr_appraisal replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self) -> None:
        module = self.env["ir.module.module"].search(
            [("name", "=", "hr_appraisal")], limit=1
        )
        self.assertTrue(module, "Module record hr_appraisal must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_bundled_dependencies_and_models_are_active(self) -> None:
        expected_deps = ["calendar", "hr_gantt", "web_hierarchy"]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        expected_models = [
            "hr.appraisal",
            "hr.appraisal.goal",
            "hr.appraisal.goal.tag",
            "hr.appraisal.note",
            "hr.appraisal.template",
            "request.appraisal",
            "hr.appraisal.campaign.wizard",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)
