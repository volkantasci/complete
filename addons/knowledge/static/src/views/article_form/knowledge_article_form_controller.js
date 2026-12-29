// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import {
    onMounted,
    onPatched,
    onWillStart,
    onWillUnmount,
    proxy,
    signal,
} from "@odoo/owl";
import { HistoryDialog } from "@html_editor/components/history_dialog/history_dialog";
import { TableOfContentManager } from "@html_editor/others/embedded_components/core/table_of_content/table_of_content_manager";
import { useSubEnv } from "@web/owl2/utils";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { useEmojiPicker } from "@web/core/emoji_picker/emoji_picker";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { usePopover } from "@web/core/popover/popover_hook";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";
import { FormController } from "@web/views/form/form_controller";
import { KnowledgeArticleSearchDialog } from "@knowledge/components/article_search_dialog/article_search_dialog";
import { KnowledgeCoverSelectorDialog } from "@knowledge/components/cover_selector_dialog/cover_selector_dialog";
import { KnowledgeMoveArticleDialog } from "@knowledge/components/move_article_dialog/move_article_dialog";
import { KnowledgeOptionsMenu } from "@knowledge/components/options_menu/options_menu";
import { KnowledgeSharePopover } from "@knowledge/components/share_popover/share_popover";
import { KnowledgeTemplatePickerDialog } from "@knowledge/components/template_picker_dialog/template_picker_dialog";
import { HISTORY_KNOWLEDGE_EMBEDDINGS } from "@knowledge/editor/knowledge_embeddings";
import { KnowledgeHtmlField } from "@knowledge/editor/knowledge_html_field";
import { KnowledgeSidePanels } from "./panels/knowledge_side_panels";
import { KnowledgeSidebar } from "./sidebar/knowledge_sidebar";

export class KnowledgeArticleFormController extends FormController {
    static template = "knowledge.ArticleFormView";
    static components = {
        ...FormController.components,
        Dropdown,
        DropdownItem,
        KnowledgeHtmlField,
        KnowledgeOptionsMenu,
        KnowledgeSidePanels,
        KnowledgeSidebar,
    };

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.action = useService("action");
        this.command = useService("command");
        this.notification = useService("notification");
        this.sidebarStore = useService("knowledge_sidebar_state");

        this.articleBodyContainerRef = signal.ref();
        this.coverContainerRef = signal.ref();
        this.shareButtonRef = signal.ref();
        this.breadcrumbEmojiRef = signal.ref();
        this.largeEmojiRef = signal.ref();

        this.isPortal = Boolean(session.knowledge_portal_mode || user.isPortal);

        this.kState = proxy({
            sidebarWidth: this.sidebarStore.getWidth(),
            sidebarCollapsed: this.sidebarStore.isCollapsed(),
            mobileSidebarOpen: false,
            treeData: { favorites: [], workspace: [], shared: [], private: [], children_by_parent: {} },
            unfoldedMainIds: this.sidebarStore.getUnfoldedIds(false),
            unfoldedFavIds: this.sidebarStore.getUnfoldedIds(true),
            hierarchy: [],
            activePanel: null, // "properties" | "toc" | "comments" | "chatter" | null
            initialCommentFilter:
                this.props.context?.knowledge_show_resolved_threads ||
                session.knowledge_show_resolved_threads
                    ? "resolved"
                    : "open",
            headings: [],
            threads: [],
            activeThreadId: false,
            commentRects: [],
            commentAvatars: [],
            repositioningCover: false,
            coverPositionDraft: 50,
            editingTitle: false,
            titleDraft: "",
            shareOpen: false,
            editorReadyKey: 0,
        });

        this.editorInstance = null;
        this.tocManager = new TableOfContentManager(() =>
            this.articleBodyContainerRef()?.querySelector(".o_knowledge_editor_editable, .o_readonly") ||
            this.articleBodyContainerRef()
        );

        this.sharePopover = usePopover(KnowledgeSharePopover, {
            position: "bottom-end",
            popoverClass: "o_knowledge_share_popover_shell shadow border rounded-3",
            onClose: () => {
                this.kState.shareOpen = false;
            },
        });

        useEmojiPicker(this.breadcrumbEmojiRef, {
            onSelect: (emoji) => this.onSelectEmoji(emoji),
        });
        useEmojiPicker(this.largeEmojiRef, {
            onSelect: (emoji) => this.onSelectEmoji(emoji),
        });

        const getCurrentArticleId = () => this.record?.resId || false;
        useSubEnv({
            knowledgePortalMode: this.isPortal,
            get knowledgeArticleId() {
                return getCurrentArticleId();
            },
            openKnowledgeArticle: (id) => this.openArticle(id),
            refreshKnowledgeSidebar: () => this.loadSidebarData(),
            knowledgeEnsureStages: (id) =>
                this.orm.call("knowledge.article", "create_default_item_stages", [[id]]),
            knowledgeEditorReady: (editor) => {
                this.editorInstance = editor;
                this.kState.editorReadyKey++;
                this.refreshTocAndHighlights();
            },
            knowledgeOnBodyChanged: () => {
                this.refreshTocAndHighlights();
            },
            knowledgeOnHeadingTitleChange: (headingText) => {
                if (this.record && !this.record.data.name && headingText) {
                    this.kState.titleDraft = headingText;
                    this.record.update({ name: headingText });
                }
            },
            knowledgeOnCommentThreadCreated: async (thread) => {
                await this.loadThreads();
                this.kState.activeThreadId = thread.id;
                this.kState.initialCommentFilter = "open";
                this.kState.activePanel = "comments";
                if (this.record?.dirty) {
                    await this.record.save();
                }
                this.refreshTocAndHighlights();
            },
            knowledgeOnSelectCommentThread: (threadId) => {
                this.kState.activeThreadId = threadId;
                this.kState.activePanel = "comments";
            },
        });

        // Keyboard shortcuts
        useHotkey("f", () => this.onOpenSearch());
        useHotkey("n", () => {
            if (!this.isPortal && this.canCreateArticle) {
                this.onCreateArticle({ isPrivate: true });
            }
        });
        useHotkey("shift+s", () => this.onToggleSharePopover());
        useHotkey("t", () => this.onToggleFavorite());
        useHotkey("d", () => {
            if (!this.isPortal) {
                this.togglePanel("chatter");
            }
        });
        useHotkey("o", () => {
            if (!this.isPortal && this.record?.data?.parent_id) {
                this.togglePanel("properties");
            }
        });
        useHotkey("control+s", () => this.onSaveArticle(), { allowRepeat: false });
        if (this.isPortal) {
            useHotkey("control+k", () => this.onOpenSearch());
        }

        let lastLoadedId = null;
        const syncActiveArticle = () => {
            const resId = this.record?.resId || false;
            if (resId !== lastLoadedId) {
                lastLoadedId = resId;
                this.kState.editingTitle = false;
                this.kState.titleDraft = this.record?.data?.name || "";
                this.onArticleChanged(resId);
            }
        };

        onWillStart(async () => {
            const initialId = this.props.resId || false;
            if (initialId) {
                lastLoadedId = initialId;
                await this.onArticleChanged(initialId);
            } else {
                await this.loadSidebarData();
            }
        });

        this._resizeListener = () => this.updateCommentOverlays();
        onMounted(() => {
            window.addEventListener("resize", this._resizeListener);
            syncActiveArticle();
            this._syncMobileDrawerBodyClass();
            this.refreshTocAndHighlights();
        });
        onPatched(() => {
            syncActiveArticle();
            this._syncMobileDrawerBodyClass();
            this.updateCommentOverlays();
        });
        onWillUnmount(() => {
            window.removeEventListener("resize", this._resizeListener);
            document.body.classList.remove("o_knowledge_mobile_drawer_open");
        });
    }

    get record() {
        return this.model?.root;
    }

    get displayedTitle() {
        return this.kState.editingTitle ? this.kState.titleDraft : this.record?.data?.name || "";
    }

    get hasArticle() {
        return Boolean(this.record && this.record.resId);
    }

    get isMobile() {
        return Boolean(this.ui?.isSmall);
    }

    get canCreateArticle() {
        return !this.isPortal || Boolean(user.userId);
    }

    get canWriteCurrent() {
        const d = this.record?.data;
        return Boolean(d && d.active && d.user_can_write && !d.is_locked);
    }

    get isBodyReadonly() {
        const d = this.record?.data;
        return !d || !d.active || !d.user_can_write || d.is_locked;
    }

    get hasPropertiesDefined() {
        const val = this.record?.data?.article_properties;
        return Array.isArray(val) && val.length > 0;
    }

    get showPropertiesButton() {
        if (this.isPortal || !this.record?.data?.parent_id) {
            return false;
        }
        return this.hasPropertiesDefined || this.kState.activePanel === "properties";
    }

    get showCommentsButton() {
        return this.kState.threads.length > 0 || this.kState.activePanel === "comments";
    }

    get showTocButton() {
        return this.kState.headings.length >= 3 || this.kState.activePanel === "toc";
    }

    get isArticleEmpty() {
        if (!this.canWriteCurrent || this.isPortal) {
            return false;
        }
        const body = (this.record?.data?.body || "").replace(/<h1[^>]*>.*?<\/h1>/is, "");
        const stripped = body.replace(/<[^>]+>/g, "").replace(/&nbsp;/g, "").trim();
        return stripped.length === 0 && !body.includes("data-embedded");
    }

    get coverStyle() {
        const pos = this.kState.repositioningCover
            ? this.kState.coverPositionDraft
            : this.record?.data?.cover_image_position ?? 50;
        return `object-position: 50% ${pos}%;`;
    }

    get breadcrumbAncestors() {
        const chain = this.kState.hierarchy || [];
        if (chain.length <= 1) {
            return { root: null, middle: [], parent: null };
        }
        if (chain.length === 2) {
            return { root: null, middle: [], parent: chain[0] };
        }
        return {
            root: chain[0],
            middle: chain.slice(1, -2),
            parent: chain[chain.length - 2],
        };
    }

    async onArticleChanged(resId) {
        this.kState.repositioningCover = false;
        this.kState.activeThreadId = false;
        if (!resId) {
            this.kState.hierarchy = [];
            this.kState.threads = [];
            this.kState.headings = [];
            this.kState.commentRects = [];
            this.kState.commentAvatars = [];
            return;
        }
        await Promise.all([this.loadSidebarData(resId), this.loadHierarchy(resId), this.loadThreads(resId)]);
        if (this.kState.initialCommentFilter === "resolved" && this.kState.threads.some((th) => th.is_resolved)) {
            this.kState.activePanel = "comments";
        }
        setTimeout(() => this.refreshTocAndHighlights(), 120);
    }

    async loadSidebarData(activeId = this.record?.resId) {
        try {
            const data = await this.orm.call("knowledge.article", "get_sidebar_articles", [], {
                unfolded_ids: this.kState.unfoldedMainIds,
                unfolded_favorite_ids: this.kState.unfoldedFavIds,
                active_article_id: activeId || false,
            });
            this.kState.treeData = data;
            if (Array.isArray(data.unfolded_ids) && data.unfolded_ids.length) {
                this.sidebarStore.addUnfolded(data.unfolded_ids, false);
                this.kState.unfoldedMainIds = this.sidebarStore.getUnfoldedIds(false);
            }
        } catch {
            // Keep existing sidebar data on transient RPC failures
        }
    }

    async loadHierarchy(resId = this.record?.resId) {
        if (!resId) {
            this.kState.hierarchy = [];
            return;
        }
        try {
            this.kState.hierarchy = await this.orm.call(
                "knowledge.article",
                "get_article_hierarchy",
                [[resId]]
            );
        } catch {
            this.kState.hierarchy = [];
        }
    }

    async loadThreads(resId = this.record?.resId) {
        if (!resId) {
            this.kState.threads = [];
            return;
        }
        try {
            const threads = await this.orm.searchRead(
                "knowledge.article.thread",
                [["article_id", "=", resId]],
                ["id", "article_anchor_text", "is_resolved", "create_uid", "write_date"],
                { order: "write_date desc, id desc" }
            );
            // Fetch latest message author partner per thread for margin avatars
            const ids = threads.map((th) => th.id);
            const authorByThread = {};
            if (ids.length) {
                const msgs = await this.orm.searchRead(
                    "mail.message",
                    [
                        ["model", "=", "knowledge.article.thread"],
                        ["res_id", "in", ids],
                    ],
                    ["res_id", "author_id"],
                    { order: "id asc", limit: 100 }
                );
                for (const m of msgs) {
                    if (!authorByThread[m.res_id] && Array.isArray(m.author_id)) {
                        authorByThread[m.res_id] = m.author_id[0];
                    }
                }
            }
            this.kState.threads = threads.map((th) => ({
                ...th,
                authorPartnerId: authorByThread[th.id] || false,
            }));
            this.updateCommentOverlays();
        } catch {
            this.kState.threads = [];
        }
    }

    refreshTocAndHighlights() {
        setTimeout(() => {
            this.tocManager.updateStructure();
            this.kState.headings = [...(this.tocManager.structure.headings || [])];
            this.updateCommentOverlays();
        }, 50);
    }

    updateCommentOverlays() {
        const container = this.articleBodyContainerRef();
        if (!container) {
            return;
        }
        const editable = container.querySelector(".o_knowledge_editor_editable, .o_readonly");
        if (!editable) {
            if (this.kState.commentRects.length || this.kState.commentAvatars.length) {
                this._lastOverlaySig = "";
                this.kState.commentRects = [];
                this.kState.commentAvatars = [];
            }
            return;
        }
        const containerRect = container.getBoundingClientRect();
        const openThreads = new Map(
            (this.kState.threads || [])
                .filter((th) => !th.is_resolved)
                .map((th) => [th.id, th])
        );

        const rects = [];
        const avatars = [];
        const starts = editable.querySelectorAll(".oe_thread_beacon[data-oe-type='threadBeaconStart']");
        for (const startEl of starts) {
            const threadId = Number(startEl.getAttribute("data-id"));
            const thread = openThreads.get(threadId);
            if (!thread) {
                continue;
            }
            const endEl = editable.querySelector(
                `.oe_thread_beacon[data-oe-type='threadBeaconEnd'][data-id='${threadId}']`
            );
            if (!endEl) {
                continue;
            }
            try {
                const range = document.createRange();
                range.setStartAfter(startEl);
                range.setEndBefore(endEl);
                const clientRects = Array.from(range.getClientRects()).filter(
                    (r) => r.width > 0 && r.height > 0
                );
                for (const r of clientRects) {
                    rects.push({
                        threadId,
                        top: r.top - containerRect.top,
                        left: r.left - containerRect.left,
                        width: r.width,
                        height: r.height,
                    });
                }
                if (clientRects.length) {
                    const first = clientRects[0];
                    avatars.push({
                        threadId,
                        top: Math.max(0, first.top - containerRect.top - 4),
                        avatarUrl: thread.authorPartnerId
                            ? `/web/image/res.partner/${thread.authorPartnerId}/avatar_128`
                            : "/mail/static/src/img/smiley/avatar.jpg",
                    });
                }
            } catch {
                // Ignore invalid cross-node ranges
            }
        }
        const sig = JSON.stringify([rects, avatars]);
        if (sig !== this._lastOverlaySig) {
            this._lastOverlaySig = sig;
            this.kState.commentRects = rects;
            this.kState.commentAvatars = avatars;
        }
    }

    // ------------------------------------------------------------------
    // Sidebar & Navigation Actions
    // ------------------------------------------------------------------

    _syncMobileDrawerBodyClass() {
        const open = Boolean(
            this.isMobile && (this.kState.mobileSidebarOpen || this.kState.activePanel)
        );
        document.body.classList.toggle("o_knowledge_mobile_drawer_open", open);
    }

    _dismissMobileEditorFocus() {
        if (document.activeElement && typeof document.activeElement.blur === "function") {
            document.activeElement.blur();
        }
        window.getSelection?.()?.removeAllRanges?.();
    }

    onToggleSidebar() {
        if (this.isMobile) {
            const nextOpen = !this.kState.mobileSidebarOpen;
            if (nextOpen) {
                this._dismissMobileEditorFocus();
            }
            this.kState.mobileSidebarOpen = nextOpen;
            this._syncMobileDrawerBodyClass();
        } else {
            this.kState.sidebarCollapsed = !this.kState.sidebarCollapsed;
            this.sidebarStore.setCollapsed(this.kState.sidebarCollapsed);
        }
    }

    onResizeSidebar(width) {
        this.kState.sidebarWidth = this.sidebarStore.setWidth(width);
    }

    async onToggleExpandNode(articleId, isFavoriteTree) {
        const nextOpen = !this.sidebarStore.isUnfolded(articleId, isFavoriteTree);
        this.sidebarStore.setUnfolded(articleId, nextOpen, isFavoriteTree);
        this.kState.unfoldedMainIds = this.sidebarStore.getUnfoldedIds(false);
        this.kState.unfoldedFavIds = this.sidebarStore.getUnfoldedIds(true);
        if (nextOpen) {
            await this.loadSidebarData();
        }
    }

    async openArticle(articleId) {
        if (!articleId) {
            return;
        }
        if (this.isMobile) {
            this.kState.mobileSidebarOpen = false;
            this._syncMobileDrawerBodyClass();
        }
        if (this.record?.dirty) {
            await this.record.save();
        }
        if (Number(this.record?.resId) === Number(articleId)) {
            await this.record.load();
            return;
        }
        await this.model.load({ resId: Number(articleId) });
    }

    async onCreateArticle({ parentId = false, isPrivate = true } = {}) {
        const newId = await this.orm.call("knowledge.article", "article_create", [false], {
            parent_id: parentId || false,
            is_private: Boolean(isPrivate && !parentId),
        });
        if (parentId) {
            this.sidebarStore.setUnfolded(parentId, true, false);
            this.kState.unfoldedMainIds = this.sidebarStore.getUnfoldedIds(false);
        }
        await this.loadSidebarData(newId);
        await this.openArticle(newId);
    }

    onOpenSearch() {
        if (this.isPortal) {
            this.dialog.add(KnowledgeArticleSearchDialog, {
                title: _t("Search Articles"),
                onSelect: (art) => this.openArticle(art.id),
            });
        } else {
            this.command.openMainPalette({ searchValue: "?" });
        }
    }

    onOpenHiddenSearch() {
        if (!this.isPortal) {
            this.command.openMainPalette({ searchValue: "$" });
        }
    }

    onOpenTemplates(applyToCurrent = false) {
        this.dialog.add(KnowledgeTemplatePickerDialog, {
            targetArticleId: applyToCurrent && this.record?.resId ? this.record.resId : false,
            onTemplateLoaded: async (articleId) => {
                await this.loadSidebarData(articleId);
                if (applyToCurrent && Number(articleId) === Number(this.record?.resId)) {
                    await this.record.load();
                    this.refreshTocAndHighlights();
                } else {
                    await this.openArticle(articleId);
                }
            },
        });
    }

    onOpenTrash() {
        this.action.doAction("knowledge.knowledge_article_action_trashed");
    }

    // ------------------------------------------------------------------
    // Topbar, Title, Emoji, Cover & Panel Actions
    // ------------------------------------------------------------------

    async onTitleInput(ev) {
        const val = ev.target.value;
        this.kState.editingTitle = true;
        this.kState.titleDraft = val;
        if (this.record) {
            await this.record.update({ name: val });
        }
    }

    async onTitleBlur() {
        this.kState.editingTitle = false;
        if (this.record?.dirty) {
            await this.record.save();
            await this.loadSidebarData();
            await this.loadHierarchy();
        }
    }

    async onSaveArticle() {
        if (this.record?.dirty) {
            await this.record.save();
            await this.loadSidebarData();
            await this.loadHierarchy();
        }
    }

    async onDiscardArticle() {
        this.kState.editingTitle = false;
        if (this.record?.dirty) {
            await this.record.discard();
            this.kState.titleDraft = this.record.data.name || "";
        }
    }

    async onSelectEmoji(emoji) {
        if (!this.canWriteCurrent) {
            return;
        }
        await this.record.update({ icon: emoji || false });
        await this.record.save();
        await this.loadSidebarData();
        await this.loadHierarchy();
    }

    async onToggleIcon() {
        if (!this.canWriteCurrent) {
            return;
        }
        if (this.record.data.icon) {
            await this.onSelectEmoji(false);
        } else {
            await this.onSelectEmoji("\u{1F4D8}");
        }
    }

    async onToggleCover() {
        if (!this.canWriteCurrent || this.isPortal) {
            return;
        }
        if (this.record.data.cover_image_id) {
            await this.record.update({ cover_image_id: false, cover_image_position: 50.0 });
            await this.record.save();
            return;
        }
        const res = await rpc(`/knowledge/article/${this.record.resId}/add_random_cover`, {
            query: this.record.data.name || "",
        });
        if (res && !res.error && res.cover_image_id) {
            await this.record.load();
        } else {
            this.onOpenCoverSelector();
        }
    }

    onOpenCoverSelector() {
        if (!this.canWriteCurrent || this.isPortal) {
            return;
        }
        this.dialog.add(KnowledgeCoverSelectorDialog, {
            articleId: this.record.resId,
            articleName: this.record.data.name || "",
            onCoverSelected: async (coverId) => {
                await this.orm.write("knowledge.article", [this.record.resId], {
                    cover_image_id: coverId,
                    cover_image_position: 50.0,
                });
                await this.record.load();
            },
        });
    }

    onStartRepositionCover() {
        this.kState.coverPositionDraft = this.record?.data?.cover_image_position ?? 50;
        this.kState.repositioningCover = true;
    }

    onCoverPointerDown(ev) {
        if (!this.kState.repositioningCover) {
            return;
        }
        ev.preventDefault();
        const startY = ev.clientY;
        const startPos = this.kState.coverPositionDraft;
        const onMove = (moveEv) => {
            const delta = ((startY - moveEv.clientY) / 200) * 100;
            this.kState.coverPositionDraft = Math.max(0, Math.min(100, Math.round(startPos + delta)));
        };
        const onUp = () => {
            window.removeEventListener("pointermove", onMove);
            window.removeEventListener("pointerup", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
    }

    async onSaveCoverPosition() {
        await this.orm.write("knowledge.article", [this.record.resId], {
            cover_image_position: this.kState.coverPositionDraft,
        });
        this.kState.repositioningCover = false;
        await this.record.load();
    }

    onCancelCoverPosition() {
        this.kState.repositioningCover = false;
    }

    async onToggleFavorite(articleId = this.record?.resId) {
        if (!articleId) {
            return;
        }
        await this.orm.call("knowledge.article", "action_toggle_favorite", [[articleId]]);
        if (Number(articleId) === Number(this.record?.resId)) {
            await this.record.load();
        }
        await this.loadSidebarData();
    }

    onToggleSharePopover(articleId = this.record?.resId) {
        if (!articleId) {
            return;
        }
        if (this.sharePopover.isOpen) {
            this.sharePopover.close();
            this.kState.shareOpen = false;
            return;
        }
        const anchor = this.shareButtonRef();
        if (!anchor) {
            return;
        }
        this.kState.shareOpen = true;
        this.sharePopover.open(anchor, {
            articleId,
            onPermissionChanged: async (info) => {
                if (info?.trashed) {
                    const homeAction = await this.orm.call("knowledge.article", "action_home_page", []);
                    await this.loadSidebarData(homeAction.res_id);
                    if (homeAction.res_id) {
                        await this.openArticle(homeAction.res_id);
                    }
                    return;
                }
                await this.record.load();
                await this.loadSidebarData();
            },
            onOpenArticle: (id) => this.openArticle(id),
        });
    }

    togglePanel(panelName) {
        if (this.kState.activePanel === panelName) {
            this.kState.activePanel = null;
        } else {
            if (this.isMobile) {
                this._dismissMobileEditorFocus();
            }
            this.kState.activePanel = panelName;
            if (panelName === "toc") {
                this.refreshTocAndHighlights();
            } else if (panelName === "comments") {
                this.loadThreads();
            }
        }
        this._syncMobileDrawerBodyClass();
        setTimeout(() => this.updateCommentOverlays(), 80);
    }

    closePanel() {
        this.kState.activePanel = null;
        this._syncMobileDrawerBodyClass();
    }

    onAddPropertiesFromMenu() {
        if (!this.record?.data?.parent_id) {
            return;
        }
        this.kState.activePanel = "properties";
        setTimeout(() => {
            this.record.model.bus.trigger("PROPERTY_FIELD:EDIT", { editable: true });
        }, 100);
    }

    async onToggleFullWidth() {
        if (!this.canWriteCurrent) {
            return;
        }
        await this.orm.write("knowledge.article", [this.record.resId], {
            full_width: !this.record.data.full_width,
        });
        await this.record.load();
        setTimeout(() => this.updateCommentOverlays(), 80);
    }

    async onToggleLock() {
        if (!this.record?.resId) {
            return;
        }
        await this.orm.call("knowledge.article", "action_set_lock", [[this.record.resId]]);
        await this.record.load();
    }

    onOpenMoveDialog(article = null) {
        const targetId = article ? article.id : this.record?.resId;
        if (!targetId) {
            return;
        }
        this.dialog.add(KnowledgeMoveArticleDialog, {
            articleId: targetId,
            articleName: article ? article.name : this.record.data.name || _t("Untitled"),
            articleIcon: article ? article.icon : this.record.data.icon,
            currentCategory: article ? article.category : this.record.data.category,
            onMoved: async () => {
                await this.record.load();
                await this.loadSidebarData();
                await this.loadHierarchy();
            },
        });
    }

    async onDuplicateArticle(articleId = this.record?.resId) {
        if (!articleId) {
            return;
        }
        const newId = await this.orm.call("knowledge.article", "action_make_copy", [[articleId]]);
        await this.loadSidebarData(newId);
        await this.openArticle(newId);
    }

    async onRenameSidebarArticle(articleId, nextName) {
        await this.orm.write("knowledge.article", [articleId], { name: nextName });
        if (Number(articleId) === Number(this.record?.resId)) {
            await this.record.load();
        }
        await this.loadSidebarData();
        await this.loadHierarchy();
    }

    onOpenVersionHistory() {
        if (!this.record?.resId) {
            return;
        }
        const historyMeta = this.record.data.html_field_history_metadata?.body || [];
        this.dialog.add(HistoryDialog, {
            recordId: this.record.resId,
            recordModel: "knowledge.article",
            versionedFieldName: "body",
            historyMetadata: historyMeta,
            embeddedComponents: HISTORY_KNOWLEDGE_EMBEDDINGS,
            restoreRequested: async (htmlContent) => {
                await this.orm.write("knowledge.article", [this.record.resId], {
                    body: htmlContent,
                });
                await this.record.load();
                this.refreshTocAndHighlights();
            },
        });
    }

    async onToggleArticleItem() {
        if (!this.record?.resId) {
            return;
        }
        await this.orm.write("knowledge.article", [this.record.resId], {
            is_article_item: !this.record.data.is_article_item,
        });
        await this.record.load();
        await this.loadSidebarData();
    }

    onDownloadPdf() {
        window.print();
    }

    async onToggleTemplateGallery() {
        await this.record.save();
        const articleId = this.record.resId;
        const nextVal = !this.record.data.is_listed_in_templates_gallery;
        await this.orm.write("knowledge.article", [articleId], {
            is_listed_in_templates_gallery: nextVal,
        });
        await this.record.load();
        this.notification.add(
            nextVal
                ? _t("Article added to Shared Templates.")
                : _t("Article removed from Shared Templates."),
            { type: "success" }
        );
    }

    async onTrashArticle(articleId = this.record?.resId) {
        if (!articleId) {
            return;
        }
        await this.orm.call("knowledge.article", "action_send_to_trash", [[articleId]]);
        this.notification.add(_t("Article moved to Trash."), { type: "info" });
        if (Number(articleId) === Number(this.record?.resId)) {
            await this.record.load();
        }
        await this.loadSidebarData();
    }

    async onRestoreArticle() {
        if (!this.record?.resId) {
            return;
        }
        await this.orm.call("knowledge.article", "action_unarchive", [[this.record.resId]]);
        await this.record.load();
        await this.loadSidebarData();
        await this.loadHierarchy();
    }

    async onJoinHiddenArticle() {
        if (!this.record?.resId) {
            return;
        }
        await this.orm.call("knowledge.article", "action_join", [[this.record.resId]]);
        await this.record.load();
        await this.loadSidebarData();
    }

    onSelectTocHeading(heading) {
        this.tocManager.scrollIntoView(heading);
    }

    onSelectCommentThread(threadId) {
        this.kState.activeThreadId = threadId;
        this.kState.activePanel = "comments";
        const container = this.articleBodyContainerRef();
        const beacon = container?.querySelector(
            `.oe_thread_beacon[data-oe-type='threadBeaconStart'][data-id='${threadId}']`
        );
        if (beacon) {
            beacon.scrollIntoView({ behavior: "smooth", block: "center" });
        }
    }

    async onQuickBuildItemDatabase(kind) {
        const plugin = this.editorInstance?.plugins?.find?.((p) => p.constructor?.id === "knowledgePowerbox");
        if (plugin) {
            if (kind === "calendar") {
                plugin.openItemCalendarConfig();
            } else {
                await plugin.insertItemView(kind);
            }
        }
    }

    async onTreeMutated() {
        await this.loadSidebarData();
        if (this.record?.resId) {
            await this.record.load();
            await this.loadHierarchy();
        }
    }
}
