// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import {
    documentsActivityView,
    documentsKanbanView,
    documentsListView,
} from "@documents/views/documents_workspace_views";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";

registry.category("isTopWindowURL").add("website_documents", ({ pathname }) => {
    const path = pathname || "";
    return path === "/my/documents" || path.startsWith("/my/documents/");
});

const workspaceWebsitePatch = {
    async loadWorkspace(options = {}) {
        await super.loadWorkspace(options);
        if (!this.ws.websiteMetaLoaded) {
            try {
                const meta = await this.orm.call(
                    "documents.document",
                    "get_website_column_metadata",
                    []
                );
                this.ws.multiWebsite = Boolean(meta?.multi_website);
                this.ws.isInternal = Boolean(meta?.is_internal);
                this.ws.availableWebsites = meta?.websites || [];
            } catch {
                this.ws.multiWebsite = false;
                this.ws.isInternal = false;
                this.ws.availableWebsites = [];
            }
            this.ws.websiteMetaLoaded = true;
        }
    },

    getAllowedWebsites(item) {
        const list = this.ws.availableWebsites || [];
        if (!item?.company_id) {
            return list;
        }
        return list.filter((site) => !site.company_id || site.company_id === item.company_id);
    },

    async onChangeDocumentWebsite(item, ev) {
        const raw = ev.target.value;
        const nextSiteId = raw ? Number(raw) : false;
        try {
            await this.orm.write("documents.document", [item.id], { website_id: nextSiteId });
            const matched = (this.ws.availableWebsites || []).find((s) => s.id === nextSiteId);
            item.website_id = nextSiteId;
            item.website_name = matched ? matched.name : "";
        } catch (err) {
            ev.target.value = item.website_id ? String(item.website_id) : "";
            this.notification.add(err?.data?.message || _t("Unable to update document website."), {
                type: "danger",
            });
        }
    },
};

for (const viewDef of [documentsKanbanView, documentsListView, documentsActivityView]) {
    if (viewDef?.Controller?.prototype) {
        patch(viewDef.Controller.prototype, workspaceWebsitePatch);
    }
}
