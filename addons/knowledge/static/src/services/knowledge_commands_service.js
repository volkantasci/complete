// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, markup, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { defaultCommandItemProps } from "@web/core/commands/command_palette";
import { user } from "@web/core/user";

export class KnowledgeArticleCommandItem extends Component {
    static template = "knowledge.ArticleCommandItem";
    props = useProps({
        ...defaultCommandItemProps,
        icon: t.any().optional(),
        articleId: t.number(),
        isFavorite: t.boolean().optional(false),
        rootArticleName: t.string().optional(""),
        headline: t.string().optional(""),
        category: t.string().optional(""),
    });

    get headlineMarkup() {
        return this.props.headline ? markup(this.props.headline) : "";
    }

    onClick(ev) {
        if (ev.ctrlKey || ev.metaKey) {
            ev.preventDefault();
            ev.stopPropagation();
            window.open(`/knowledge/article/${this.props.articleId}`, "_blank", "noopener");
        }
    }
}

export class KnowledgeAdvancedSearchCommandItem extends Component {
    static template = "knowledge.AdvancedSearchCommandItem";
    props = useProps({
        ...defaultCommandItemProps,
    });
}

registry.category("command_setup").add("?", {
    debounceDelay: 200,
    emptyMessage: _t("No matching articles found."),
    name: _t("articles"),
    placeholder: _t("Search an article..."),
});

registry.category("command_setup").add("$", {
    debounceDelay: 200,
    emptyMessage: _t("No hidden workspace articles found."),
    name: _t("hidden articles"),
    placeholder: _t("Search hidden workspace articles to join..."),
});

registry.category("command_categories").add("knowledge_articles", {}, { sequence: 10 });
registry.category("command_categories").add("knowledge_extra", {}, { sequence: 20 });

const commandProviderRegistry = registry.category("command_provider");

commandProviderRegistry.add("knowledge_articles", {
    namespace: "?",
    async provide(options) {
        const orm = useService("orm");
        const action = useService("action");
        if (!user.userId || user.isPublic) {
            return [];
        }
        const query = (options.searchValue || "").trim();
        let articles = [];
        try {
            articles = await orm.call("knowledge.article", "get_user_sorted_articles", [query], {
                limit: 10,
                hidden_mode: false,
            });
        } catch {
            return [];
        }

        const commands = articles.map((art) => ({
            Component: KnowledgeArticleCommandItem,
            name: art.name || _t("Untitled"),
            category: "knowledge_articles",
            props: {
                articleId: art.id,
                icon: art.icon,
                isFavorite: Boolean(art.is_user_favorite),
                rootArticleName: art.root_article_name || "",
                headline: art.headline || "",
                category: art.category || "",
            },
            action() {
                action.doAction("knowledge.knowledge_article_action_form", {
                    additionalContext: {},
                    props: { resId: art.id },
                });
            },
        }));

        if (!articles.length && query.length >= 3) {
            commands.push({
                name: _t('Create "%s"', query),
                category: "knowledge_extra",
                async action() {
                    const newId = await orm.call("knowledge.article", "article_create", [query], {
                        is_private: true,
                    });
                    action.doAction("knowledge.knowledge_article_action_form", {
                        props: { resId: newId },
                    });
                },
            });
        }

        commands.push({
            Component: KnowledgeAdvancedSearchCommandItem,
            name: _t("Advanced Search"),
            category: "knowledge_extra",
            hotkey: "alt+b",
            action() {
                const matchedIds = articles.map((a) => a.id);
                const domain = query && matchedIds.length ? [["id", "in", matchedIds]] : [["is_template", "=", false]];
                action.doAction("knowledge.knowledge_article_action", {
                    additionalContext: {
                        search_default_filter_articles: 1,
                    },
                    props: query && matchedIds.length ? { domain } : {},
                });
            },
        });

        return commands;
    },
});

commandProviderRegistry.add("knowledge_hidden_articles", {
    namespace: "$",
    async provide(options) {
        const orm = useService("orm");
        const action = useService("action");
        if (!user.userId || user.isPublic) {
            return [];
        }
        const query = (options.searchValue || "").trim();
        let articles = [];
        try {
            articles = await orm.call("knowledge.article", "get_user_sorted_articles", [query], {
                limit: 10,
                hidden_mode: true,
            });
        } catch {
            return [];
        }
        return articles.map((art) => ({
            Component: KnowledgeArticleCommandItem,
            name: art.name || _t("Untitled"),
            category: "knowledge_articles",
            props: {
                articleId: art.id,
                icon: art.icon,
                isFavorite: false,
                rootArticleName: art.root_article_name || "",
                headline: "",
                category: art.category || "",
            },
            async action() {
                await orm.call("knowledge.article", "action_join", [[art.id]]);
                action.doAction("knowledge.knowledge_article_action_form", {
                    props: { resId: art.id },
                });
            },
        }));
    },
});
