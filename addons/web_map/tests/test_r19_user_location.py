# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWebMapUserLocationUI(HttpCase):
    def _create_map_probe(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Map Location Probe",
                "partner_latitude": 50.85,
                "partner_longitude": 4.35,
            }
        )
        view = self.env["ir.ui.view"].create(
            {
                "name": "test.web_map.user_location",
                "model": "res.partner",
                "type": "map",
                "arch": '<map res_partner="id"><field name="phone"/></map>',
            }
        )
        action = self.env["ir.actions.act_window"].create(
            {
                "name": "Map Location Probe",
                "res_model": "res.partner",
                "view_mode": "map,list,form",
                "view_id": view.id,
                "domain": [("id", "=", partner.id)],
                "path": "web-map-user-location-probe",
            }
        )
        return action

    def test_05_map_user_location_copy_anchor_and_toggle(self):
        action = self._create_map_probe()
        self.authenticate("admin", "admin")
        script = r'''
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
                const findModel = () => {
                    const root = odoo.__WOWL_DEBUG__ && odoo.__WOWL_DEBUG__.root;
                    if (!root) return null;
                    const stack = [root.__owl__ || root, root];
                    const seen = new Set();
                    while (stack.length) {
                        const node = stack.pop();
                        if (!node || seen.has(node)) continue;
                        seen.add(node);
                        const comp = node.component || node;
                        if (comp && comp.model && comp.model.state)
                            return comp.model;
                        if (node.__owl__) stack.push(node.__owl__);
                        const children = node.children || {};
                        for (const key of Object.keys(children))
                            stack.push(children[key]);
                    }
                    return null;
                };
                await waitFor(".o_map_view .o_map_gps_btn");
                const btn = document.querySelector(
                    ".o_map_view .o_map_gps_btn"
                );
                const isActive = () => btn.classList.contains("active");
                let model = null;
                for (let i = 0; i < 50 && !model; i++) {
                    model = findModel();
                    if (!model) await new Promise((r) => setTimeout(r, 100));
                }
                if (!model) throw new Error("Map model not reachable");
                const savedKey = model._userPosStorageKey();
                // Other installed apps may seed company coordinates as the
                // fallback anchor; start from an empty selection.
                window.localStorage.removeItem(savedKey);
                model.state.userPosition = null;
                model._recomputeRoutes();
                await new Promise((r) => setTimeout(r, 250));
                if (isActive())
                    throw new Error("GPS button should start inactive");
                window.localStorage.setItem(savedKey, JSON.stringify({
                    lat: 48.8566,
                    lng: 2.3522,
                    title: "Seed",
                    address: "Paris",
                    isBrowserGps: false,
                }));
                const viewData = { userPosition: null };
                await model._resolveUserAnchor(viewData);
                if (!viewData.userPosition)
                    throw new Error("Explicit data not filled");
                if (viewData.userPosition === model.state.userPosition)
                    throw new Error("Explicit data position must be copied");
                if (viewData.userPosition.lat !== 48.8566)
                    throw new Error("Unexpected copied latitude");
                model.state.userPosition = null;
                await model._resolveUserAnchor();
                const first = model.state.userPosition;
                if (!first || first.lat !== 48.8566)
                    throw new Error("_resolveUserAnchor() did not resolve state");
                model.state.userPosition = null;
                await model._resolveUserAnchor();
                if (model.state.userPosition === first)
                    throw new Error("state.userPosition aliases previous object");
                window.localStorage.removeItem(savedKey);
                model.state.userPosition = null;
                model._recomputeRoutes();
                try {
                    navigator.geolocation.getCurrentPosition = (success) =>
                        success({ coords: { latitude: 48.8566, longitude: 2.3522 } });
                } catch (e) {
                    // fall through: activateBrowserGps handles unavailable geolocation
                }
                btn.click();
                await new Promise((r) => setTimeout(r, 500));
                if (!isActive() || !model.state.userPosition)
                    throw new Error("First click should show the position");
                btn.click();
                await new Promise((r) => setTimeout(r, 300));
                if (isActive() || model.state.userPosition)
                    throw new Error("Second click should clear position");
                btn.click();
                await new Promise((r) => setTimeout(r, 500));
                if (!isActive() || !model.state.userPosition)
                    throw new Error("Third click should re-resolve position");
                console.log("test successful");
            })().catch((e) => console.error(e));
        '''
        self.browser_js(
            f"/odoo/action-{action.id}",
            script,
            "",
            login="admin",
            timeout=120,
        )
