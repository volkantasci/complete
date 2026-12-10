// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { KnowledgeSharePopover } from "@knowledge/components/share_popover/share_popover";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(KnowledgeSharePopover.prototype, {
    get webShareHeading() {
        return this.state.panel?.website_published
            ? _t("Article shared to web")
            : _t("Share to web");
    },

    get webShareSubtext() {
        return this.state.panel?.website_published
            ? _t("Anyone holding the link can view this page")
            : _t("Publish a read-only link for visitors");
    },

    async onToggleWebPublish(ev) {
        if (!this.canEditPermissions || this.state.webSaving) {
            return;
        }
        const nextFlag = Boolean(ev.target.checked);
        this.state.webSaving = true;
        try {
            this.state.panel = await this.orm.call(
                "knowledge.article",
                "action_set_web_publication",
                [[this.props.articleId], nextFlag]
            );
            this.props.onPermissionChanged?.();
        } finally {
            this.state.webSaving = false;
        }
    },

    async onCopyPublicLink() {
        const rel = this.state.panel?.website_url || `/knowledge/article/${this.props.articleId}`;
        const absolute = new URL(rel, browser.location.origin).toString();
        try {
            await browser.navigator.clipboard.writeText(absolute);
        } catch {
            // Clipboard permission may be unavailable in non-HTTPS contexts
        }
        this.notification.add(_t("Public article link copied to clipboard."), { type: "success" });
    },
});
