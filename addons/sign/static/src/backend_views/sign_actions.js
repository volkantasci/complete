// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";

async function copyTextSafe(text) {
    if (!text) {
        return false;
    }
    try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(text);
            return true;
        }
    } catch {
        // Clipboard permission unavailable in non-HTTPS or headless browsers
    }
    try {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
        return true;
    } catch {
        return false;
    }
}

registry.category("actions").add("sign_share_and_close_action", async (env, action) => {
    const params = action.params || {};
    const shareLink = params.share_link || "";
    if (shareLink) {
        await copyTextSafe(shareLink);
        env.services.notification.add("Share link copied to clipboard.", { type: "success" });
    }
    return env.services.action.doAction({ type: "ir.actions.act_window_close" });
});

registry.category("actions").add("sign_download_document_and_return", async (env, action) => {
    const params = action.params || {};
    const url = params.url || "";
    if (url) {
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = "";
        anchor.style.display = "none";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
    }
    return env.services.action.doAction({ type: "ir.actions.act_window_close" });
});
