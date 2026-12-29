// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { getEmbeddedProps } from "@html_editor/others/embedded_component_utils";
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { KnowledgeAnnexePickerDialog } from "@knowledge/components/annexe_picker_dialog/annexe_picker_dialog";

export class EmbeddedArticleIndexComponent extends Component {
    static template = "knowledge.EmbeddedArticleIndex";

    props = useProps({
        host: t.object(),
        articleId: t.any().optional(false),
        articles: t.array(t.object()).optional([]),
        showNested: t.boolean().optional(true),
        readonly: t.boolean().optional(false),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.state = proxy({
            loading: true,
            showNested: this.props.showNested !== false,
            items: [],
            hasAnnexes: false,
            canWrite: false,
        });
        onWillStart(() => this.loadChildren());
    }

    get targetArticleId() {
        return (
            this.props.articleId ||
            this.env.knowledgeArticleId ||
            this.env.editorShared?.getRecordInfo?.()?.resId ||
            false
        );
    }

    async loadChildren() {
        const artId = this.targetArticleId;
        if (!artId) {
            this.state.loading = false;
            this.state.items = [];
            return;
        }
        this.state.loading = true;
        try {
            const [artInfo] = await this.orm.read("knowledge.article", [artId], [
                "user_can_write",
                "origin_template_id",
            ]);
            this.state.canWrite = Boolean(artInfo?.user_can_write) && !this.props.readonly;
            if (artInfo?.origin_template_id && this.state.canWrite) {
                const annexes = await this.orm.call("knowledge.article", "get_suggested_templates", [
                    [artId],
                ]);
                this.state.hasAnnexes = Array.isArray(annexes) && annexes.some((a) => !a.already_loaded);
            } else {
                this.state.hasAnnexes = false;
            }

            const domain = this.state.showNested
                ? [
                      ["id", "child_of", artId],
                      ["id", "!=", artId],
                      ["is_article_item", "=", false],
                      ["is_template", "=", false],
                      ["active", "=", true],
                  ]
                : [
                      ["parent_id", "=", artId],
                      ["is_article_item", "=", false],
                      ["is_template", "=", false],
                      ["active", "=", true],
                  ];

            const rows = await this.orm.searchRead(
                "knowledge.article",
                domain,
                ["id", "name", "display_name", "icon", "parent_id", "parent_path", "sequence"],
                { order: "sequence asc, id asc", limit: 100 }
            );
            const baseDepth = rows.length
                ? Math.min(...rows.map((r) => (r.parent_path || "").split("/").filter(Boolean).length))
                : 0;
            this.state.items = rows.map((r) => ({
                ...r,
                depth: Math.max(
                    0,
                    (r.parent_path || "").split("/").filter(Boolean).length - baseDepth
                ),
            }));
        } catch {
            this.state.items = [];
        } finally {
            this.state.loading = false;
        }
    }

    async onToggleNested() {
        this.state.showNested = !this.state.showNested;
        await this.loadChildren();
    }

    async onRefresh() {
        await this.loadChildren();
    }

    onOpenArticle(articleId) {
        if (this.env.openKnowledgeArticle) {
            this.env.openKnowledgeArticle(articleId);
        } else {
            this.action.doAction("knowledge.knowledge_article_action_form", {
                props: { resId: articleId },
            });
        }
    }

    async onAddArticle() {
        const artId = this.targetArticleId;
        if (!artId) {
            return;
        }
        const newId = await this.orm.call("knowledge.article", "article_create", [false], {
            parent_id: artId,
        });
        await this.loadChildren();
        this.env.refreshKnowledgeSidebar?.();
        this.onOpenArticle(newId);
    }

    onLoadTemplateAnnexe() {
        const artId = this.targetArticleId;
        if (!artId) {
            return;
        }
        this.dialog.add(KnowledgeAnnexePickerDialog, {
            articleId: artId,
            onLoaded: async (childId) => {
                await this.loadChildren();
                this.env.refreshKnowledgeSidebar?.();
                this.onOpenArticle(childId);
            },
        });
    }
}

export const articleIndexEmbedding = {
    name: "articleIndex",
    Component: EmbeddedArticleIndexComponent,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
};

export const readonlyArticleIndexEmbedding = {
    name: "articleIndex",
    Component: EmbeddedArticleIndexComponent,
    getProps: (host) => ({ host, readonly: true, ...getEmbeddedProps(host) }),
};
