# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPlanningApp(TransactionCase):
    """Verify planning replaces the CE upsell stub with Complete's AGPL-3 app."""

    def test_module_metadata_is_agpl_and_installable(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "planning")], limit=1
        )
        self.assertTrue(module, "Module record planning must exist")
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.to_buy, "Enterprise upsell flag to_buy must be cleared")
        self.assertEqual(module.license, "AGPL-3")
        self.assertEqual(module.author, "Complete contributors")
        self.assertTrue(module.application)

    def test_standalone_models_menus_and_actions_are_active(self):
        expected_models = [
            "planning.role",
            "planning.slot.template",
            "planning.recurrency",
            "planning.planning",
            "planning.calendar.resource",
            "planning.slot",
            "planning.analysis.report",
            "planning.send",
        ]
        for model_name in expected_models:
            self.assertIn(model_name, self.env, f"Missing model {model_name}")
            self.assertGreaterEqual(self.env[model_name].search_count([]), 0)

        for xmlid in (
            "planning.planning_menu_root",
            "planning.planning_action_schedule_by_resource",
            "planning.planning_action_schedule_by_role",
            "planning.planning_action_my_calendar",
            "planning.planning_action_open_shift",
            "planning.planning_report_action_analysis",
            "planning.planning_action_roles",
            "planning.planning_action_shift_template",
            "planning.planning_action_resources",
            "planning.planning_action_settings",
            "planning.planning_send_action",
            "planning.report_planning_slot",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), f"Missing {xmlid}")
