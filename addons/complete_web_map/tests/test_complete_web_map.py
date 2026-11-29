# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteWebMap(TransactionCase):
    def test_map_view_validation(self):
        view = self.env["ir.ui.view"].create({
            "name": "test.map.valid",
            "model": "res.partner",
            "type": "map",
            "arch": (
                '<map string="Contacts Map" routing="1" panel_title="Locations">'
                '<field name="phone"/>'
                "</map>"
            ),
        })
        self.assertEqual(view.type, "map")
        self.assertEqual(view._get_view_info()["map"]["icon"], "map")

        with self.assertRaises(ValidationError):
            self.env["ir.ui.view"].create({
                "name": "test.map.invalid",
                "model": "res.partner",
                "type": "map",
                "arch": '<map bad_attr="1"/>',
            })

    def test_map_read_pins_unlocated_and_haversine_route(self):
        Partner = self.env["res.partner"]
        ist = Partner.create({
            "name": "Istanbul HQ",
            "city": "Istanbul",
            "partner_latitude": 41.0082,
            "partner_longitude": 28.9784,
            "phone": "+90 212 000 0000",
        })
        ank = Partner.create({
            "name": "Ankara Branch",
            "city": "Ankara",
            "partner_latitude": 39.9334,
            "partner_longitude": 32.8597,
        })
        unloc = Partner.create({
            "name": "No Coords Partner",
            "partner_latitude": 0.0,
            "partner_longitude": 0.0,
        })

        data = Partner.complete_map_read(
            domain=[("id", "in", [ist.id, ank.id, unloc.id])],
            display_fields=["phone"],
            order="id asc",
            routing=True,
        )
        self.assertEqual(len(data["pins"]), 2)
        self.assertEqual(len(data["unlocated"]), 1)
        self.assertEqual(data["unlocated"][0]["id"], unloc.id)
        # Straight-line distance Istanbul -> Ankara is ~350 km
        self.assertGreater(data["total_distance_km"], 330.0)
        self.assertLess(data["total_distance_km"], 370.0)
        self.assertIn("openstreetmap.org/directions", data["route_url"])
        self.assertEqual(data["pins"][0]["details"][0]["value"], "+90 212 000 0000")

        # Also works indirectly via partner_field on res.users
        user_data = self.env["res.users"].complete_map_read(
            domain=[("partner_id", "=", ist.id)],
            partner_field="partner_id",
        )
        self.assertEqual(user_data["unlocated"], [])


@tagged("post_install", "-at_install")
class TestCompleteWebMapUI(HttpCase):
    def test_map_view_renders_pins_and_route_in_browser(self):
        Partner = self.env["res.partner"]
        ist = Partner.create({
            "name": "Map Probe Istanbul",
            "city": "Istanbul",
            "partner_latitude": 41.0082,
            "partner_longitude": 28.9784,
        })
        ank = Partner.create({
            "name": "Map Probe Ankara",
            "city": "Ankara",
            "partner_latitude": 39.9334,
            "partner_longitude": 32.8597,
        })
        view = self.env["ir.ui.view"].create({
            "name": "test.partner.map.ui",
            "model": "res.partner",
            "type": "map",
            "arch": '<map string="TR Map" routing="1"><field name="city"/></map>',
        })
        action = self.env["ir.actions.act_window"].create({
            "name": "Map UI Probe",
            "res_model": "res.partner",
            "view_mode": "map,list",
            "view_id": view.id,
            "domain": [("id", "in", [ist.id, ank.id])],
            "path": "complete-map-probe",
        })
        self.browser_js(
            f"/odoo/action-{action.id}",
            """
            (async () => {
                const deadline = Date.now() + 20000;
                while (Date.now() < deadline) {
                    const pins = document.querySelectorAll(".o_map_pin");
                    const dist = document.querySelector(".o_map_route_distance");
                    if (pins.length === 2 && dist && dist.textContent.includes("km")) {
                        console.log("test successful");
                        return;
                    }
                    await new Promise((r) => setTimeout(r, 100));
                }
                console.error("Map pins or route distance never appeared");
            })();
            """,
            ready="!!document.querySelector('.o_complete_map_view')",
            login="admin",
        )
