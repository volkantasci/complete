// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { useAutofocus, useService } from "@web/core/utils/hooks";

export class KnowledgeArticleSearchDialog extends Component {
    static template = "knowledge.ArticleSearchDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        onSelect: t.function(),
        title: t.string().optional(_t("Search an Article")),
        onlyWritable: t.boolean().optional(false),
        parentArticleId: t.any().optional(false),
        allowCreate: t.boolean().optional(false),
    });

    autofocusRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        useAutofocus({ ref: this.autofocusRef });
        this.state = proxy({
            query: "",
            articles: [],
            loading: false,
        });
        this._debounceTimer = null;
        onWillStart(() => this.fetchArticles(""));
    }

    async fetchArticles(query) {
        this.state.loading = true;
        try {
            const results = await this.orm.call(
                "knowledge.article",
                "get_user_sorted_articles",
                [query || ""],
                { limit: 20, hidden_mode: false }
            );
            if (this.props.onlyWritable && results.length) {
                const ids = results.map((r) => r.id);
                const readable = await this.orm.read("knowledge.article", ids, ["user_can_write"]);
                const writableIds = new Set(readable.filter((r) => r.user_can_write).map((r) => r.id));
                this.state.articles = results.filter((r) => writableIds.has(r.id));
            } else {
                this.state.articles = results;
            }
        } finally {
            this.state.loading = false;
        }
    }

    onInput(ev) {
        const value = ev.target.value;
        this.state.query = value;
        clearTimeout(this._debounceTimer);
        this._debounceTimer = setTimeout(() => this.fetchArticles(value), 180);
    }

    async onPickArticle(article) {
        await this.props.onSelect(article);
        this.props.close();
    }

    async onCreateAndPick() {
        const title = this.state.query.trim();
        if (!title) {
            return;
        }
        const newId = await this.orm.call("knowledge.article", "article_create", [title], {
            parent_id: this.props.parentArticleId || false,
            is_private: !this.props.parentArticleId,
        });
        await this.props.onSelect({
            id: newId,
            name: title,
            display_name: title,
            icon: false,
        });
        this.props.close();
    }
}
