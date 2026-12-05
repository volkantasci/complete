/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

/**
 * Client action `social.ConnectAccount`:
 * Opens a centered 800x800 popup window for account authorization and listens
 * for the same-origin `social-authentication-done` postMessage to close and soft-reload.
 */
async function connectSocialAccountAction(env, action) {
    const params = action.params || {};
    const url = params.url;
    if (!url) {
        env.services.notification.add(
            _t("Unable to start account connection: missing redirect URL."),
            { type: "danger" }
        );
        return;
    }

    const width = 800;
    const height = 800;
    const left = Math.max(0, Math.round(window.screenX + (window.outerWidth - width) / 2));
    const top = Math.max(0, Math.round(window.screenY + (window.outerHeight - height) / 2));
    const popup = window.open(
        url,
        "social_connect_account",
        `width=${width},height=${height},left=${left},top=${top},resizable=yes,scrollbars=yes`
    );

    if (!popup) {
        // Fallback when popup blockers prevent opening a new window
        window.location.href = url;
        return;
    }

    const onMessage = (ev) => {
        if (ev.origin !== window.location.origin) {
            return;
        }
        if (ev.data === "social-authentication-done") {
            window.removeEventListener("message", onMessage);
            try {
                popup.close();
            } catch {
                // Ignore cross-window close restrictions
            }
            env.services.action.doAction({
                type: "ir.actions.client",
                tag: "soft_reload",
            });
        }
    };
    window.addEventListener("message", onMessage);
}

registry.category("actions").add("social.ConnectAccount", connectSocialAccountAction);
