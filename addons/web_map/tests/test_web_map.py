# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from unittest.mock import MagicMock, patch

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebMapBackend(TransactionCase):
    def test_01_map_view_schema_validation_and_default_view_A10(self):
        # Valid map view with routing="optimized", top-level field, and single <popover>
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.web_map.valid",
                "model": "res.partner",
                "type": "map",
                "arch": (
                    '<map res_partner="id" routing="optimized" limit="50">'
                    '<field name="phone"/>'
                    '<popover><field name="city"/></popover>'
                    "</map>"
                ),
            }
        )
        self.assertEqual(view.type, "map")
        self.assertTrue(view._is_qweb_based_view("map"))
        self.assertEqual(view._get_view_info()["map"]["icon"], "location_on")

        # Two <popover> elements rejected
        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create(
                {
                    "name": "test.web_map.two_popovers",
                    "model": "res.partner",
                    "type": "map",
                    "arch": (
                        '<map res_partner="id">'
                        "<popover/><popover/>"
                        "</map>"
                    ),
                }
            )

        # Invalid routing value rejected
        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create(
                {
                    "name": "test.web_map.bad_routing",
                    "model": "res.partner",
                    "type": "map",
                    "arch": '<map res_partner="id" routing="teleport"/>',
                }
            )

        # _get_default_map_view succeeds on model with partner_id, raises UserError otherwise
        user_map = self.env["res.users"]._get_default_map_view()
        self.assertEqual(user_map.tag, "map")
        self.assertEqual(user_map.get("res_partner"), "partner_id")

        with self.assertRaises(UserError):
            self.env["res.currency"]._get_default_map_view()

    def test_02_partner_complete_address_and_internal_coord_write_A10(self):
        Partner = self.env["res.partner"]
        partner = Partner.create(
            {
                "name": "Map Test Partner",
                "street": "4557 De Silva St",
                "city": "Fremont",
                "zip": "94538",
            }
        )
        self.assertIn("4557 De Silva St", partner.contact_address_complete or "")
        self.assertIn("Fremont", partner.contact_address_complete or "")
        self.assertIn("partner_latitude", Partner._address_fields())
        self.assertNotIn("partner_latitude", Partner._formatting_address_fields())

        # Internal user without partner write ACL can persist geocoded coordinates via RPC
        plain_user = self.env["res.users"].create(
            {
                "name": "Plain Internal Map Viewer",
                "login": "plain_map_viewer",
                "email": "plain_map@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        ok = Partner.with_user(plain_user).update_latitude_longitude(
            [{"id": partner.id, "partner_latitude": 37.5485, "partner_longitude": -121.9886}]
        )
        self.assertTrue(ok)
        partner.invalidate_recordset(["partner_latitude", "partner_longitude"])
        self.assertAlmostEqual(partner.partner_latitude, 37.5485, places=4)
        self.assertAlmostEqual(partner.partner_longitude, -121.9886, places=4)

        # Out-of-bounds coordinates are ignored
        Partner.with_user(plain_user).update_latitude_longitude(
            [{"id": partner.id, "partner_latitude": 120.0, "partner_longitude": -121.9886}]
        )
        self.assertAlmostEqual(partner.partner_latitude, 37.5485, places=4)

    def test_03_settings_mapbox_token_validation_A10(self):
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_str("web_enterprise.token_map_box", "pk.test_token_123")
        self.assertEqual(icp.get_str("web_enterprise.token_map_box"), "pk.test_token_123")

        # Onchange rejects HTTP 401 and resets token cleanly
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        target = "odoo.addons.web_map.models.res_config_settings.requests.head"
        with patch(target, return_value=mock_resp):
            cfg = self.env["res.config.settings"].new({"map_box_token": "pk.invalid_new_token"})
            res = cfg._onchange_map_box_token()
            self.assertEqual(cfg.map_box_token, "")
            self.assertIn("warning", res)

        icp.set_str("web_enterprise.token_map_box", "")


@tagged("post_install", "-at_install")
class TestWebMapUI(HttpCase):
    def _create_map_probe(self):
        Partner = self.env["res.partner"]
        p1 = Partner.create(
            {
                "name": "Alpha HQ",
                "street": "4557 De Silva St",
                "city": "Fremont",
                "partner_latitude": 37.5485,
                "partner_longitude": -121.9886,
                "phone": "+1 510 555 0101",
            }
        )
        p2 = Partner.create(
            {
                "name": "Alpha Branch Same Coords",
                "street": "4557 De Silva St",
                "city": "Fremont",
                "partner_latitude": 37.5485,
                "partner_longitude": -121.9886,
            }
        )
        p3 = Partner.create(
            {
                "name": "Unlocated Lead Partner",
                "partner_latitude": 0.0,
                "partner_longitude": 0.0,
            }
        )
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.web_map.ui.contacts",
                "model": "res.partner",
                "type": "map",
                "arch": (
                    '<map res_partner="id" routing="optimized">'
                    '<field name="phone"/>'
                    "</map>"
                ),
            }
        )
        action = self.env["ir.actions.act_window"].create(
            {
                "name": "Map Probe Contacts",
                "res_model": "res.partner",
                "view_mode": "map,list,form",
                "view_id": view.id,
                "domain": [("id", "in", [p1.id, p2.id, p3.id])],
                "path": "web-map-probe",
            }
        )
        return action

    def test_04_map_headless_chrome_split_popover_unlocated_and_dark_mode(self):
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_str("web_enterprise.token_map_box", "pk.session_check_123")
        self.authenticate("admin", "admin")
        resp = self.url_open(
            "/web/session/get_session_info",
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {}}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp.json().get("result", {}).get("map_box_token"),
            "pk.session_check_123",
        )
        icp.set_str("web_enterprise.token_map_box", "")

        action = self._create_map_probe()
        self.browser_js(
            f"/odoo/action-{action.id}",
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

                await waitFor(".o_map_view .o_map_canvas_pane");
                await waitFor(".o_map_sidebar");
                await waitFor(".o_map_google_btn");
                await waitFor(".o_map_floating_banner");
                await waitFor(".o_map_pin");
                await waitFor(".o_map_unlocated_header");

                // Sidebar click on shared coords -> scoped to clicked record (F3)
                const row = Array.from(document.querySelectorAll(".o_map_list_row"))
                    .find((b) => b.textContent.includes("Alpha HQ"));
                if (!row) throw new Error("Alpha HQ sidebar row missing");
                row.click();
                await waitFor(".o_map_popover .o_map_popover_nav_btn");
                const popTitle = document.querySelector(".o_map_popover_title").textContent.trim();
                const openBtn = document.querySelector(".o_map_popover_open_btn");
                const openLabel = openBtn.textContent.trim();
                if (popTitle !== "Alpha HQ" || openLabel !== "Edit") {
                    throw new Error(
                        "Expected sidebar click popover Alpha HQ/Edit, got " +
                        popTitle + "/" + openLabel
                    );
                }

                // Direct click on stacked pin -> opens multi-record "2 Records" + "View" popover
                document.querySelector(".o_map_pin").click();
                await new Promise((r) => setTimeout(r, 150));
                const mTitle = document.querySelector(".o_map_popover_title").textContent.trim();
                const mBtn = document.querySelector(".o_map_popover_open_btn").textContent.trim();
                if (!mTitle.includes("2") || mBtn !== "View") {
                    throw new Error(
                        "Expected stacked marker click 2 Records/View, got " +
                        mTitle + "/" + mBtn
                    );
                }

                // Expand Unlocated section -> shows Unlocated Lead Partner
                document.querySelector(".o_map_unlocated_header").click();
                await waitFor(".o_map_unlocated_rows .o_map_list_row");

                // Switch Map -> List -> Map and verify Unlocated fold state persists (F4)
                const listBtn = document.querySelector(".o_switch_view.o_list");
                if (listBtn) {
                    listBtn.click();
                    await waitFor(".o_list_view");
                    document.querySelector(".o_switch_view.o_map").click();
                    await waitFor(".o_map_view .o_map_unlocated_rows .o_map_list_row");
                }

                // Dismiss routing banner
                const closeBanner = document.querySelector(".o_map_floating_banner .btn-close");
                if (closeBanner) {
                    closeBanner.click();
                    await new Promise((r) => setTimeout(r, 150));
                    if (document.querySelector(".o_map_floating_banner")) {
                        throw new Error("Routing notice banner did not dismiss");
                    }
                }
                console.log("test successful");
            })().catch((e) => console.error(e));
            """,
            login="admin",
            timeout=90,
        )

        # Dark theme verification (web_map depends on web_enterprise)
        admin = self.env.ref("base.user_admin")
        settings = self.env["res.users.settings"]._find_or_create_for_user(admin)
        prev_scheme = settings.color_scheme
        settings.color_scheme = "dark"
        self.addCleanup(lambda: setattr(settings, "color_scheme", prev_scheme))
        self.browser_js(
            f"/odoo/action-{action.id}",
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
                const sidebar = await waitFor(".o_map_view .o_map_sidebar");
                await waitFor(".o_map_pin");
                const bg = getComputedStyle(sidebar).backgroundColor;
                const m = bg.match(/\\d+/g);
                if (!m || Math.max(+m[0], +m[1], +m[2]) > 90) {
                    throw new Error("Expected dark sidebar surface, got " + bg);
                }
                console.log("test successful");
            })().catch((e) => console.error(e));
            """,
            login="admin",
            timeout=90,
        )
