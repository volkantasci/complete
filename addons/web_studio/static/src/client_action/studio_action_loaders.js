// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { loadBundle } from "@web/core/assets";
import { cookie } from "@web/core/browser/cookie";
import { download } from "@web/core/network/download";
import { registry } from "@web/core/registry";

const actionsReg = registry.category("actions");

function activeStudioBundle() {
    const dark =
        cookie.get("color_scheme") === "dark" ||
        document.documentElement.classList.contains("o_dark");
    return dark ? "web_studio.studio_assets_dark" : "web_studio.studio_assets";
}

const studioActionLoader = async (env, action) => {
    await loadBundle(activeStudioBundle());
    if (actionsReg.get("studio") === studioActionLoader) {
        return;
    }
    return action;
};
studioActionLoader.target = "fullscreen";
studioActionLoader.path = "studio";
actionsReg.add("studio", studioActionLoader);

const appCreatorActionLoader = async (env) => {
    await env.services.studio.openAppCreator();
};
appCreatorActionLoader.target = "fullscreen";
actionsReg.add("action_web_studio_app_creator", appCreatorActionLoader);

actionsReg.add("studio_export_action", async (env, action) => {
    const wizardId = (action.params && action.params.wizard_id) || "";
    await download({
        url: "/web_studio/export",
        data: wizardId ? { active_id: wizardId } : {},
    });
});

actionsReg.add("action_web_studio_leave_with", async (env, action) => {
    const nextAction = action.params && action.params.action;
    await env.services.studio.leave(nextAction || null);
});
