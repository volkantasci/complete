// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, markup, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { HtmlViewer } from "@html_editor/components/html_viewer/html_viewer";
import { READONLY_KNOWLEDGE_EMBEDDINGS } from "@knowledge/editor/knowledge_embeddings";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { useSubEnv } from "@web/owl2/utils";

export class KnowledgeTemplatePickerDialog extends Component {
    static template = "knowledge.TemplatePickerDialog";
    static components = { Dialog, HtmlViewer };

    props = useProps({
        targetArticleId: t.any().optional(false),
        onTemplateLoaded: t.function(),
        close: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            loading: true,
            applying: false,
            sharedTemplates: [],
            categories: [],
            selected: null,
        });
        const getSelectedId = () => this.state.selected?.id || false;
        useSubEnv({
            get knowledgeArticleId() {
                return getSelectedId();
            },
        });
        onWillStart(() => this.loadTemplates());
    }

    async loadTemplates() {
        this.state.loading = true;
        try {
            const data = await this.orm.call("knowledge.article", "get_available_templates", []);
            this.state.sharedTemplates = data.shared_templates || [];
            this.state.categories = data.categories || [];
            if (this.state.sharedTemplates.length) {
                this.state.selected = this.state.sharedTemplates[0];
            } else if (this.state.categories.length && this.state.categories[0].templates?.length) {
                this.state.selected = this.state.categories[0].templates[0];
            }
        } finally {
            this.state.loading = false;
        }
    }

    get previewConfig() {
        const body = this.state.selected?.body || "";
        return {
            value: markup(body),
            embeddedComponents: READONLY_KNOWLEDGE_EMBEDDINGS,
        };
    }

    onSelectTemplate(tpl) {
        this.state.selected = tpl;
    }

    async onRemoveTemplate(ev, tpl) {
        ev.stopPropagation();
        if (tpl.is_shared_template) {
            await this.orm.write("knowledge.article", [tpl.id], {
                is_listed_in_templates_gallery: false,
            });
        } else {
            await this.orm.unlink("knowledge.article", [tpl.id]);
        }
        await this.loadTemplates();
    }

    async onLoadTemplate() {
        if (!this.state.selected || this.state.applying) {
            return;
        }
        this.state.applying = true;
        try {
            let articleId;
            if (this.props.targetArticleId) {
                articleId = await this.orm.call(
                    "knowledge.article",
                    "apply_template",
                    [[this.props.targetArticleId], this.state.selected.id]
                );
            } else {
                articleId = await this.orm.call(
                    "knowledge.article",
                    "create_article_from_template",
                    [this.state.selected.id]
                );
            }
            await this.props.onTemplateLoaded(articleId);
            this.props.close();
        } finally {
            this.state.applying = false;
        }
    }
}
