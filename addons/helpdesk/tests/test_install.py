# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskApp(TransactionCase):
    """Verify helpdesk replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "helpdesk")], limit=1
        )
        self.assertTrue(module, "Module record helpdesk must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_bundled_dependencies_and_models_are_active(self):
        expected_deps = [
            "helpdesk_mgmt",
            "helpdesk_mgmt_merge",
            "helpdesk_mgmt_project",
            "helpdesk_mgmt_rating",
            "helpdesk_mgmt_sla",
            "helpdesk_mgmt_timesheet",
            "helpdesk_mgmt_fieldservice",
            "helpdesk_type",
            "complete_helpdesk_ai",
        ]
        installed = set(
            self.env["ir.module.module"]
            .search([("name", "in", expected_deps), ("state", "=", "installed")])
            .mapped("name")
        )
        self.assertEqual(installed, set(expected_deps))

        expected_models = [
            "helpdesk.ticket",
            "helpdesk.ticket.team",
            "helpdesk.ticket.stage",
            "helpdesk.sla",
            "helpdesk.ticket.sla",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)
