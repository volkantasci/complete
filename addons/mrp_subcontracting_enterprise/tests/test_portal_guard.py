# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
from pathlib import Path

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSubcontractingPortalGuard(TransactionCase):
    def test_manifest_bundle_prepends_guard_before_portal_entry(self):
        manifest_path = Path(__file__).resolve().parents[1] / "__manifest__.py"
        manifest = ast.literal_eval(manifest_path.read_text(encoding="utf-8"))
        self.assertTrue(manifest.get("auto_install"))
        self.assertIn("mrp_subcontracting", manifest.get("depends", []))
        bundle = manifest.get("assets", {}).get("mrp_subcontracting.webclient", [])
        expected = (
            "before",
            "mrp_subcontracting/static/src/subcontracting_portal/main.js",
            "mrp_subcontracting_enterprise/static/src/js/portal_services_guard.js",
        )
        self.assertIn(expected, bundle)
        js_path = (
            Path(__file__).resolve().parents[1]
            / "static" / "src" / "js" / "portal_services_guard.js"
        )
        source = js_path.read_text(encoding="utf-8")
        for service in ("studio", "studio_legacy", "spreadsheet"):
            self.assertIn(service, source)
        self.assertIn('registry.category("services")', source)
        self.assertIn(".remove(", source)

    def test_asset_paths_include_guard_before_main(self):
        paths = self.env["ir.asset"]._get_asset_paths("mrp_subcontracting.webclient", {})
        clean = [
            (p[0] if isinstance(p, (tuple, list)) else p).lstrip("/")
            for p in paths
        ]
        guard = "mrp_subcontracting_enterprise/static/src/js/portal_services_guard.js"
        main = "mrp_subcontracting/static/src/subcontracting_portal/main.js"
        self.assertIn(guard, clean)
        self.assertIn(main, clean)
        self.assertLess(clean.index(guard), clean.index(main))
