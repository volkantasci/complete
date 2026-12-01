// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { isHtmlContentSupported } from "@html_editor/core/selection_plugin";
import { Plugin } from "@html_editor/plugin";
import { MAIN_PLUGINS } from "@html_editor/plugin_sets";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";
import { KnowledgeArticleSearchDialog } from "@knowledge/components/article_search_dialog/article_search_dialog";

export class KnowledgeArticleLinkPlugin extends Plugin {
    static id = "knowledgeArticleLink";
    static dependencies = ["selection", "dom", "history", "dialog"];

    resources = {
        user_commands: [
            {
                id: "insertKnowledgeArticleLink",
                title: _t("Article"),
                description: _t("Insert a link to a Knowledge article"),
                icon: "article",
                isAvailable: (selection) => isHtmlContentSupported(selection),
                run: () => this.openArticleLinkPicker(),
            },
        ],
        powerbox_items: [
            withSequence(60, {
                categoryId: "navigation",
                commandId: "insertKnowledgeArticleLink",
                keywords: [_t("knowledge"), _t("wiki"), _t("page"), _t("link")],
            }),
        ],
    };

    setup() {
        this.addDomListener(this.editable, "click", (ev) => {
            const link = ev.target?.closest?.("a.o_knowledge_article_link");
            if (!link) {
                return;
            }
            const resId = Number(link.dataset.res_id || link.getAttribute("data-res_id"));
            if (!resId) {
                return;
            }
            if (ev.ctrlKey || ev.metaKey) {
                return;
            }
            const openFn = this.config.knowledgeOpenArticle;
            if (openFn) {
                ev.preventDefault();
                ev.stopPropagation();
                openFn(resId);
            }
        });
    }

    openArticleLinkPicker() {
        const recordInfo = this.config.getRecordInfo?.() || {};
        const parentArticleId =
            recordInfo.resModel === "knowledge.article" ? recordInfo.resId : false;

        this.dependencies.dialog.addDialog(KnowledgeArticleSearchDialog, {
            title: _t("Link an Article"),
            allowCreate: Boolean(parentArticleId),
            parentArticleId,
            onSelect: (article) => {
                const anchor = this.document.createElement("a");
                anchor.className = "o_knowledge_article_link";
                anchor.setAttribute("href", `/knowledge/article/${article.id}`);
                anchor.setAttribute("data-res_id", String(article.id));
                anchor.textContent = article.icon
                    ? `${article.icon} ${article.name || _t("Untitled")}`
                    : article.name || _t("Untitled");
                this.dependencies.dom.insert(anchor);
                this.dependencies.dom.insert(this.document.createTextNode("\u00A0"));
                this.dependencies.history.addStep();
            },
        });
    }
}

// Register `/article` globally across all Odoo HTML editors
if (!MAIN_PLUGINS.includes(KnowledgeArticleLinkPlugin)) {
    MAIN_PLUGINS.push(KnowledgeArticleLinkPlugin);
}
