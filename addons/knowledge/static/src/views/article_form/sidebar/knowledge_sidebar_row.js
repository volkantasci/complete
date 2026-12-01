// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";

export class KnowledgeSidebarRow extends Component {
    static template = "knowledge.SidebarRow";
    static components = { Dropdown, DropdownItem, KnowledgeSidebarRow };

    props = useProps({
        article: t.object(),
        section: t.string(),
        depth: t.number().optional(0),
        activeArticleId: t.any().optional(false),
        childrenByParent: t.object().optional({}),
        unfoldedIds: t.array().optional([]),
        isFavoriteTree: t.boolean().optional(false),
        isPortal: t.boolean().optional(false),
        dragState: t.object().optional({}),
        onSelectArticle: t.function(),
        onToggleExpand: t.function(),
        onCreateChild: t.function(),
        onToggleFavorite: t.function(),
        onOpenShare: t.function(),
        onRenameArticle: t.function(),
        onMoveArticle: t.function(),
        onDuplicateArticle: t.function(),
        onTrashArticle: t.function(),
        onDragStartRow: t.function(),
        onDragOverRow: t.function(),
        onDropRow: t.function(),
        onDragEndRow: t.function(),
    });

    setup() {
        this.state = proxy({
            renaming: false,
            renameValue: "",
            hover: false,
        });
    }

    get isActive() {
        return Number(this.props.activeArticleId) === Number(this.props.article.id);
    }

    get isExpanded() {
        return (this.props.unfoldedIds || []).includes(Number(this.props.article.id));
    }

    get childArticles() {
        return this.props.childrenByParent?.[this.props.article.id] || [];
    }

    get indentStyle() {
        return `padding-left: ${8 + this.props.depth * 18}px;`;
    }

    get dropIndicatorClass() {
        const ds = this.props.dragState;
        if (!ds || ds.overId !== this.props.article.id || ds.overSection !== this.props.section) {
            return "";
        }
        if (ds.invalid) {
            return "o_knowledge_drop_invalid";
        }
        if (ds.position === "inside") {
            return "o_knowledge_drop_inside";
        }
        if (ds.position === "after") {
            return "o_knowledge_drop_after";
        }
        return "o_knowledge_drop_before";
    }

    onClickRow() {
        if (!this.state.renaming) {
            this.props.onSelectArticle(this.props.article.id);
        }
    }

    onClickCaret(ev) {
        ev.stopPropagation();
        if (this.props.article.has_article_children) {
            this.props.onToggleExpand(this.props.article.id, this.props.isFavoriteTree);
        } else {
            this.onClickRow();
        }
    }

    onOpenNewTab() {
        window.open(`/knowledge/article/${this.props.article.id}`, "_blank", "noopener");
    }

    onStartRename() {
        this.state.renameValue = this.props.article.name || "";
        this.state.renaming = true;
    }

    async onCommitRename() {
        if (!this.state.renaming) {
            return;
        }
        const nextName = this.state.renameValue.trim() || _t("Untitled");
        this.state.renaming = false;
        if (nextName !== this.props.article.name) {
            await this.props.onRenameArticle(this.props.article.id, nextName);
        }
    }

    onRenameKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onCommitRename();
        } else if (ev.key === "Escape") {
            ev.preventDefault();
            this.state.renaming = false;
        }
    }

    onDragStart(ev) {
        ev.stopPropagation();
        this.props.onDragStartRow(ev, this.props.article, this.props.section);
    }

    onDragOver(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        this.props.onDragOverRow(ev, this.props.article, this.props.section);
    }

    onDrop(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        this.props.onDropRow(ev, this.props.article, this.props.section);
    }
}
