# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestMarketingAutomationApp(TransactionCase):
    """Verify marketing_automation replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self) -> None:
        module = self.env["ir.module.module"].search(
            [("name", "=", "marketing_automation")], limit=1
        )
        self.assertTrue(module, "Module record marketing_automation must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_dependencies_models_and_crons_are_active(self) -> None:
        expected_deps = ["mass_mailing", "resource"]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        for model_name in (
            "marketing.campaign",
            "marketing.activity",
            "marketing.participant",
            "marketing.trace",
            "marketing.campaign.test",
        ):
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)

        for xmlid in (
            "marketing_automation.ir_cron_campaign_sync_participants",
            "marketing_automation.ir_cron_campaign_execute_activities",
            "marketing_automation.ir_cron_activity_check_activities_status",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), f"Missing {xmlid}")
