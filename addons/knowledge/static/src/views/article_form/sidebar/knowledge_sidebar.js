// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { KnowledgeSidebarRow } from "./knowledge_sidebar_row";

export class KnowledgeSidebar extends Component {
    static template = "knowledge.Sidebar";
    static components = { KnowledgeSidebarRow };

    props = useProps({
        treeData: t.object(),
        activeArticleId: t.any().optional(false),
        unfoldedMainIds: t.array().optional([]),
        unfoldedFavIds: t.array().optional([]),
        width: t.number().optional(300),
        collapsed: t.boolean().optional(false),
        isMobile: t.boolean().optional(false),
        mobileOpen: t.boolean().optional(false),
        isPortal: t.boolean().optional(false),
        canCreate: t.boolean().optional(true),
        onToggleCollapse: t.function(),
        onResizeWidth: t.function(),
        onOpenSearch: t.function(),
        onOpenHiddenSearch: t.function(),
        onCreateArticle: t.function(),
        onSelectArticle: t.function(),
        onToggleExpand: t.function(),
        onToggleFavorite: t.function(),
        onOpenShare: t.function(),
        onRenameArticle: t.function(),
        onMoveArticle: t.function(),
        onDuplicateArticle: t.function(),
        onTrashArticle: t.function(),
        onOpenTemplates: t.function(),
        onOpenTrash: t.function(),
        onTreeMutated: t.function(),
    });

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.state = proxy({
            foldedSections: {
                favorites: false,
                workspace: false,
                shared: false,
                private: false,
            },
            dragging: false,
            overTrash: false,
            dragState: {
                article: null,
                fromSection: null,
                overId: null,
                overSection: null,
                position: "before",
                invalid: false,
            },
        });
    }

    get sidebarStyle() {
        if (this.props.isMobile) {
            return "";
        }
        if (this.props.collapsed) {
            return "width: 0px; min-width: 0px;";
        }
        return `width: ${this.props.width}px; min-width: ${this.props.width}px;`;
    }

    toggleSection(section) {
        this.state.foldedSections[section] = !this.state.foldedSections[section];
    }

    onStartResize(ev) {
        if (this.props.isMobile) {
            return;
        }
        ev.preventDefault();
        const startX = ev.clientX;
        const startWidth = this.props.width;
        const onMove = (moveEv) => {
            const nextWidth = startWidth + (moveEv.clientX - startX);
            this.props.onResizeWidth(nextWidth);
        };
        const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
    }

    onDragStartRow(ev, article, section) {
        this.state.dragging = true;
        this.state.dragState.article = article;
        this.state.dragState.fromSection = section;
        if (ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            ev.dataTransfer.setData("text/plain", String(article.id));
        }
    }

    onDragOverRow(ev, targetArticle, targetSection) {
        const dragged = this.state.dragState.article;
        if (!dragged || dragged.id === targetArticle.id) {
            return;
        }
        const rect = ev.currentTarget.getBoundingClientRect();
        const relY = (ev.clientY - rect.top) / Math.max(rect.height, 1);
        let position = "before";
        if (targetSection !== "favorites" && relY > 0.3 && relY < 0.72) {
            position = "inside";
        } else if (relY >= 0.72) {
            position = "after";
        }

        let invalid = false;
        if (position === "inside" && !targetArticle.user_can_write) {
            invalid = true;
        }
        if (
            targetSection === "shared" &&
            !targetArticle.parent_id &&
            position !== "inside" &&
            dragged.category === "private"
        ) {
            invalid = true;
        }
        if (this.props.isPortal && targetSection === "workspace" && position !== "inside") {
            invalid = true;
        }

        this.state.dragState.overId = targetArticle.id;
        this.state.dragState.overSection = targetSection;
        this.state.dragState.position = position;
        this.state.dragState.invalid = invalid;
    }

    async onDropRow(ev, targetArticle, targetSection) {
        const dragged = this.state.dragState.article;
        const fromSection = this.state.dragState.fromSection;
        const position = this.state.dragState.position;
        const invalid = this.state.dragState.invalid;
        this.onDragEndRow();

        if (!dragged || dragged.id === targetArticle.id) {
            return;
        }

        if (invalid) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Cannot Move Article"),
                body:
                    targetSection === "shared" && dragged.category === "private"
                        ? _t(
                              "A Shared root article requires at least two active members. Use the Share menu first before placing it in Shared."
                          )
                        : _t("You do not have edit permissions on the selected drop destination."),
                confirmLabel: _t("OK"),
                confirm: () => {},
            });
            return;
        }

        // Favorites top-level resequence
        if (fromSection === "favorites" && targetSection === "favorites") {
            const favList = (this.props.treeData.favorites || []).map((f) => f.id);
            const fromIdx = favList.indexOf(dragged.id);
            const toIdx = favList.indexOf(targetArticle.id);
            if (fromIdx >= 0 && toIdx >= 0) {
                favList.splice(fromIdx, 1);
                const insertIdx = position === "after" ? toIdx + (fromIdx < toIdx ? 0 : 1) : toIdx;
                favList.splice(insertIdx, 0, dragged.id);
                await this.orm.call("knowledge.article.favorite", "resequence_favorites", [favList]);
                await this.props.onTreeMutated();
            }
            return;
        }

        const parentId = position === "inside" ? targetArticle.id : targetArticle.parent_id || false;
        const beforeId = position === "before" ? targetArticle.id : false;
        const targetCategory = parentId ? targetArticle.category : targetSection;
        const categoryChanged = dragged.category && targetCategory && dragged.category !== targetCategory;

        const executeMove = async () => {
            await this.orm.call("knowledge.article", "move_to", [[dragged.id]], {
                parent_id: parentId || false,
                before_article_id: beforeId || false,
                category: parentId ? false : targetCategory,
            });
            await this.props.onTreeMutated();
        };

        if (categoryChanged) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Confirm Permission Change"),
                body: _t(
                    "Moving '%s' into %s will change its visibility and sharing permissions. Continue?",
                    dragged.name || _t("Untitled"),
                    targetCategory
                ),
                confirmLabel: _t("Move Article"),
                confirm: executeMove,
                cancel: () => {},
            });
        } else {
            await executeMove();
        }
    }

    onDragOverSection(ev, section) {
        if (!this.state.dragging) {
            return;
        }
        ev.preventDefault();
    }

    async onDropSection(ev, section) {
        ev.preventDefault();
        const dragged = this.state.dragState.article;
        this.onDragEndRow();
        if (!dragged || section === "favorites") {
            return;
        }
        if (section === "shared" && dragged.category === "private") {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Cannot Move Article"),
                body: _t("A Shared root article requires at least two active members. Share the article first."),
                confirmLabel: _t("OK"),
                confirm: () => {},
            });
            return;
        }
        const runMove = async () => {
            await this.orm.call("knowledge.article", "move_to", [[dragged.id]], {
                parent_id: false,
                category: section,
            });
            await this.props.onTreeMutated();
        };
        if (dragged.category !== section) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Confirm Permission Change"),
                body: _t("Moving '%s' into %s will change who can access it. Continue?", dragged.name || _t("Untitled"), section),
                confirmLabel: _t("Move Article"),
                confirm: runMove,
                cancel: () => {},
            });
        } else {
            await runMove();
        }
    }

    onDragOverTrash(ev) {
        if (!this.state.dragging) {
            return;
        }
        ev.preventDefault();
        this.state.overTrash = true;
    }

    onDragLeaveTrash() {
        this.state.overTrash = false;
    }

    async onDropTrash(ev) {
        ev.preventDefault();
        const dragged = this.state.dragState.article;
        this.onDragEndRow();
        if (dragged) {
            await this.props.onTrashArticle(dragged.id);
        }
    }

    onDragEndRow() {
        this.state.dragging = false;
        this.state.overTrash = false;
        this.state.dragState.article = null;
        this.state.dragState.fromSection = null;
        this.state.dragState.overId = null;
        this.state.dragState.overSection = null;
        this.state.dragState.invalid = false;
    }
}
