// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { HtmlField, htmlField } from "@html_editor/fields/html_field";
import { registry } from "@web/core/registry";
import { KNOWLEDGE_EMBEDDINGS, READONLY_KNOWLEDGE_EMBEDDINGS } from "./knowledge_embeddings";
import { KnowledgeArticleLinkPlugin } from "./plugins/knowledge_article_link_plugin";
import { KnowledgeCommentsPlugin } from "./plugins/knowledge_comments_plugin";
import { KnowledgeHeadingLinkPlugin } from "./plugins/knowledge_heading_link_plugin";
import { KnowledgePowerboxPlugin } from "./plugins/knowledge_powerbox_plugin";
import { KnowledgeTitlePlugin } from "./plugins/knowledge_title_plugin";

export class KnowledgeHtmlField extends HtmlField {
    get classList() {
        return [...super.classList, "o_knowledge_editor_editable"];
    }

    getConfig() {
        const config = super.getConfig();
        const extraPlugins = [
            KnowledgePowerboxPlugin,
            KnowledgeTitlePlugin,
            KnowledgeCommentsPlugin,
            KnowledgeHeadingLinkPlugin,
        ];
        if (!config.Plugins.includes(KnowledgeArticleLinkPlugin)) {
            extraPlugins.push(KnowledgeArticleLinkPlugin);
        }
        config.Plugins = [...config.Plugins, ...extraPlugins];

        // Hide /file upload command for portal users
        if (this.env.knowledgePortalMode) {
            config.Plugins = config.Plugins.filter((P) => P.id !== "embeddedFile" && P.id !== "file");
        }

        config.resources = {
            ...config.resources,
            embedded_components: KNOWLEDGE_EMBEDDINGS,
        };
        config.embeddedComponentInfo = config.embeddedComponentInfo || {
            app: this.app,
            env: this.env,
        };
        config.knowledgeOpenArticle = (id) => this.env.openKnowledgeArticle?.(id);
        config.knowledgeEnsureStages = (id) => this.env.knowledgeEnsureStages?.(id);
        config.knowledgeOnHeadingTitleChange = (title) =>
            this.env.knowledgeOnHeadingTitleChange?.(title);
        config.knowledgeOnCommentThreadCreated = (thread) =>
            this.env.knowledgeOnCommentThreadCreated?.(thread);
        config.knowledgeOnSelectCommentThread = (threadId) =>
            this.env.knowledgeOnSelectCommentThread?.(threadId);
        return config;
    }

    getReadonlyConfig() {
        const config = super.getReadonlyConfig();
        return {
            ...config,
            embeddedComponents: READONLY_KNOWLEDGE_EMBEDDINGS,
        };
    }

    onEditorLoad(editor) {
        super.onEditorLoad(editor);
        this.env.knowledgeEditorReady?.(editor);
    }

    onChange() {
        super.onChange();
        this.env.knowledgeOnBodyChanged?.();
    }
}

export const knowledgeHtmlField = {
    ...htmlField,
    component: KnowledgeHtmlField,
};

registry.category("fields").add("knowledge_html", knowledgeHtmlField);
