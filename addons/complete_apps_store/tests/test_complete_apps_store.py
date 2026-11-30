# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

EXACT_NAME_APPS = (
    "accountant",
    "web_studio",
    "timesheet_grid",
    "knowledge",
    "helpdesk",
    "hr_appraisal",
    "marketing_automation",
    "mrp_plm",
    "quality_control",
    "planning",
    "sale_subscription",
    "sign",
    "stock_barcode",
    "mrp_workorder",
)


@tagged("post_install", "-at_install")
class TestCompleteAppsStore(TransactionCase):
    def test_apps_action_hides_to_buy_stubs(self):
        action = self.env.ref("base.open_module_tree")
        domain = safe_eval(action.domain or "[]")
        self.assertIn(("to_buy", "=", False), domain)
        visible_apps = self.env["ir.module.module"].search(domain + [("application", "=", True)])
        self.assertFalse(visible_apps.filtered("to_buy"))

    def test_module_views_strip_pricing_upgrade_links(self):
        for xml_id in ("base.module_view_kanban", "base.module_form"):
            view = self.env.ref(xml_id)
            arch = view.get_combined_arch()
            self.assertNotIn("odoo.com/pricing", arch, xml_id)

    def test_exact_name_complete_apps_have_no_to_buy_flag(self):
        self.env["ir.module.module"].update_list()
        modules = self.env["ir.module.module"].search([("name", "in", list(EXACT_NAME_APPS))])
        self.assertEqual(set(modules.mapped("name")), set(EXACT_NAME_APPS))
        for mod in modules:
            self.assertFalse(mod.to_buy, f"{mod.name} must not be marked to_buy")
            self.assertEqual(mod.license, "AGPL-3", f"{mod.name} must carry AGPL-3 license")
            self.assertTrue(mod.application, f"{mod.name} must be listed as an App")

    def test_settings_refuses_to_buy_stub_install(self):
        stub = self.env["ir.module.module"].search([("to_buy", "=", True)], limit=1)
        if not stub:
            self.skipTest("All known modules are implemented locally (no to_buy stubs)")
        with self.assertRaises(UserError):
            self.env["res.config.settings"]._install_modules(stub)

    def test_settings_maps_installed_complete_modules(self):
        IrModule = self.env["ir.module.module"].sudo()
        Settings = self.env["res.config.settings"]
        if "module_account_extract" in Settings._fields:
            ocr_mod = IrModule._get("complete_account_ocr")
            defaults = Settings.default_get(["module_account_extract"])
            expected = bool(ocr_mod and ocr_mod.state == "installed")
            self.assertEqual(defaults.get("module_account_extract"), expected)


@tagged("post_install", "-at_install")
class TestCompleteAppsStoreUI(HttpCase):
    def test_apps_and_settings_have_no_enterprise_upsells(self):
        self.browser_js(
            "/odoo/apps",
            """
            (async () => {
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_modules_kanban .o_kanban_record");
                const upsellLinks = document.querySelectorAll('a[href*="odoo.com/pricing"]');
                if (upsellLinks.length) {
                    throw new Error("Found pricing upsell links in Apps: " + upsellLinks.length);
                }
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )
        self.browser_js(
            "/odoo/settings",
            """
            (async () => {
                const waitFor = async (sel, ms = 15000) => {
                    const end = Date.now() + ms;
                    while (Date.now() < end) {
                        const el = document.querySelector(sel);
                        if (el) return el;
                        await new Promise((r) => setTimeout(r, 100));
                    }
                    throw new Error("Timed out waiting for " + sel);
                };
                await waitFor(".o_settings_container");
                const badges = document.querySelectorAll(".o_enterprise_label");
                if (badges.length) {
                    throw new Error("Found Enterprise upsell badges in Settings: " + badges.length);
                }
                console.log("test successful");
            })().catch((e) => { console.error(e); });
            """,
            login="admin",
            timeout=90,
        )
