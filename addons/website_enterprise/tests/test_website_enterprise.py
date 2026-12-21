# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteEnterprise(TransactionCase):
    def test_frontend_app_switcher_links_directly_to_backend(self):
        layout = self.env.ref("website_enterprise.layout")
        self.assertEqual(layout.inherit_id, self.env.ref("website.layout"))
        combined = self.env.ref("website.layout")._get_combined_arch()
        buttons = combined.xpath(
            "//a[contains(@class, 'o_frontend_to_backend_apps_btn')]"
        )
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0].get("href"), "/odoo")
        self.assertFalse(buttons[0].get("data-bs-toggle"))
        self.assertFalse(
            combined.xpath(
                "//div[contains(@class, 'o_frontend_to_backend_apps_menu')]"
            )
        )

    def test_configurator_features_bind_shipped_modules(self):
        appointment_feature = self.env.ref(
            "website_enterprise.feature_module_appointment"
        )
        helpdesk_feature = self.env.ref(
            "website_enterprise.feature_module_helpdesk"
        )
        self.assertEqual(appointment_feature.name, "Appointment")
        self.assertEqual(appointment_feature.feature_url, "/appointment")
        self.assertEqual(helpdesk_feature.name, "Helpdesk")
        self.assertEqual(helpdesk_feature.feature_url, "/helpdesk")
        modules = self.env["ir.module.module"]
        appointment_module = modules.search([("name", "=", "appointment")], limit=1)
        helpdesk_module = modules.search([("name", "=", "website_helpdesk")], limit=1)
        if appointment_module:
            self.assertEqual(appointment_feature.module_id, appointment_module)
            self.assertFalse(appointment_feature.page_view_id)
        else:
            self.assertFalse(appointment_feature.module_id)
            self.assertTrue(appointment_feature.page_view_id)
        if helpdesk_module:
            self.assertEqual(helpdesk_feature.module_id, helpdesk_module)
            self.assertFalse(helpdesk_feature.page_view_id)
        else:
            self.assertFalse(helpdesk_feature.module_id)
            self.assertTrue(helpdesk_feature.page_view_id)

    def test_appointment_snippets_registered(self):
        external = self.env.ref("website_enterprise.external_snippets")
        self.assertEqual(external.inherit_id, self.env.ref("website.snippets"))
        self.assertEqual(external.priority, 15)
        self.assertTrue(self.env.ref("website_enterprise.appointments_hook"))
        self.assertTrue(self.env.ref("website_enterprise.appointments_snippet"))
        self.assertTrue(self.env.ref("website_enterprise.appointment_snippet"))
        snippets_arch = self.env.ref("website.snippets")._get_combined_arch()
        snippet_refs = [
            node.get("t-snippet")
            for node in snippets_arch.xpath("//t[@t-snippet]")
        ]
        self.assertIn("website_enterprise.appointments_snippet", snippet_refs)
        self.assertIn("website_enterprise.appointment_snippet", snippet_refs)
        hook = self.env.ref("website_enterprise.appointments_hook")
        self.assertIn("appointments_hook", str(hook.arch_db))

    def test_manifest_assets_and_no_generator_upsell(self):
        manifest = get_manifest("website_enterprise")
        self.assertEqual(manifest["license"], "AGPL-3")
        self.assertIn("web.assets_backend", manifest["assets"])
        self.assertIn("website.assets_editor", manifest["assets"])
        self.assertNotIn("website_generator", manifest["depends"])
