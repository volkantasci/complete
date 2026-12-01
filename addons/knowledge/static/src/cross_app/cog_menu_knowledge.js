// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KnowledgeArticleSearchDialog } from "@knowledge/components/article_search_dialog/article_search_dialog";

const SUPPORTED_EMBED_VIEW_TYPES = new Set([
    "list",
    "kanban",
    "calendar",
    "graph",
    "pivot",
    "hierarchy",
]);

function escapeHtmlAttr(str) {
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/'/g, "&#39;")
        .replace(/"/g, "&quot;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
}

export class KnowledgeCogMenu extends Component {
    static template = "knowledge.CogMenu";
    static components = { Dropdown, DropdownItem };

    setup() {
        this.dialog = useService("dialog");
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
    }

    _buildViewPayload() {
        const config = this.env.config || {};
        const searchModel = this.env.searchModel;
        return {
            resModel: searchModel?.resModel || config.resModel || "",
            viewType: config.viewType || "list",
            actionXmlId: config.actionXmlId || false,
            actionId: config.actionId || false,
            displayName: config.getDisplayName ? config.getDisplayName() : _t("Embedded View"),
            domain: searchModel?.domain || [],
            context: searchModel?.context || {},
            groupBy: searchModel?.groupBy || [],
        };
    }

    onInsertView(asLink = false) {
        const payload = this._buildViewPayload();
        const { orm, action, notification } = this.env.services;
        this.dialog.add(KnowledgeArticleSearchDialog, {
            title: asLink ? _t("Insert link in an article") : _t("Insert view in an article"),
            onlyWritable: true,
            onSelect: async (article) => {
                const [rec] = await orm.read("knowledge.article", [article.id], ["body"]);
                const existing = (rec && rec.body) || "";
                const embeddedProps = escapeHtmlAttr(
                    JSON.stringify(
                        asLink
                            ? {
                                  name: payload.displayName,
                                  viewProps: payload,
                              }
                            : {
                                  viewProps: payload,
                              }
                    )
                );
                const snippet = asLink
                    ? `<p><span data-embedded="viewLink" data-embedded-props="${embeddedProps}" data-oe-protected="true">${escapeHtmlAttr(payload.displayName)}</span></p>`
                    : `<div data-embedded="view" data-embedded-props="${embeddedProps}" data-oe-protected="true"></div>`;
                await orm.write("knowledge.article", [article.id], {
                    body: `${existing}${snippet}`,
                });
                notification.add(
                    asLink
                        ? _t("Inserted view link into %s.", article.display_name)
                        : _t("Inserted view into %s.", article.display_name),
                    { type: "success" }
                );
                action.doAction("knowledge.knowledge_article_action_form", {
                    props: { resId: article.id },
                });
            },
        });
    }
}

registry.category("cogMenu").add(
    "knowledge-menu",
    {
        Component: KnowledgeCogMenu,
        groupNumber: 10,
        isDisplayed: (env) =>
            Boolean(
                env.config &&
                    SUPPORTED_EMBED_VIEW_TYPES.has(env.config.viewType) &&
                    env.searchModel &&
                    env.searchModel.resModel !== "knowledge.article" &&
                    !env.inDialog
            ),
    },
    { sequence: 20 }
);
