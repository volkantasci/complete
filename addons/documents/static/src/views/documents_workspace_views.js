// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillStart, proxy, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { DocumentsDetailsPanel } from "../components/documents_details_panel";
import { DocumentsPreviewViewer } from "../components/documents_preview_viewer";
import { DocumentsShareDialog } from "../components/documents_share_dialog";
import { generateDocumentThumbnail, supportsThumbnailGeneration } from "./documents_pdf_thumbnails";

const PREF_VIEW_KEY = "complete.documents.view_mode";
const PREF_PANEL_KEY = "complete.documents.right_panel_open";

function makeDocumentsWorkspaceController(BaseController, defaultMode) {
    return class DocumentsWorkspaceController extends BaseController {
        static template = "documents.DocumentsWorkspaceView";
        static components = {
            ...BaseController.components,
            Dropdown,
            DropdownItem,
            DocumentsDetailsPanel,
            DocumentsPreviewViewer,
        };

        setup() {
            super.setup();
            this.orm = useService("orm");
            this.action = useService("action");
            this.dialog = useService("dialog");
            this.notification = useService("notification");
            this._thumbnailsRequested = new Set();

            const savedPanel = browser.localStorage.getItem(PREF_PANEL_KEY);
            const panelOpen = savedPanel === null ? true : savedPanel === "1";
            const savedView = browser.localStorage.getItem(PREF_VIEW_KEY);
            const initialViewMode =
                defaultMode === "kanban" && savedView === "list" ? "list" : defaultMode;

            const actionCtx = {
                ...(this.action?.currentController?.action?.context || {}),
                ...(this.env.searchModel?.globalContext || {}),
                ...(this.props.context || {}),
            };
            const hasNoShortcutsFacet = (sm) => {
                if (!sm) {
                    return false;
                }
                const items = Object.values(sm.searchItems || {});
                const activeIds = new Set((sm.query || []).map((q) => q.searchItemId));
                if (items.some((it) => it.name === "no_shortcuts" && activeIds.has(it.id))) {
                    return true;
                }
                return (sm.facets || []).some((f) =>
                    /no shortcuts/i.test(
                        [f.title, f.label, ...(Array.isArray(f.values) ? f.values : [])]
                            .filter(Boolean)
                            .join(" ")
                    )
                );
            };
            const facetNoShortcuts = hasNoShortcutsFacet(this.env.searchModel);
            this._hasNoShortcutsFacet = hasNoShortcutsFacet;
            this._initialActionCtx = actionCtx;

            this.ws = proxy({
                loading: true,
                viewMode: initialViewMode,
                folderKey: "COMPANY",
                activeFolder: null,
                breadcrumbs: [],
                folderTree: [],
                companyExpanded: true,
                myDriveExpanded: true,
                subfolders: [],
                files: [],
                totalCount: 0,
                pinnedActions: [],
                allEmbeddedActions: [],
                searchFields: [],
                searchField: null,
                searchFieldLabel: "",
                searchDropdownOpen: false,
                noShortcuts: Boolean(actionCtx.search_default_no_shortcuts || facetNoShortcuts),
                spreadsheetsOnly: Boolean(actionCtx.search_default_spreadsheets),
                isInternalUser: false,
                spreadsheetEnabled: false,
                expandedFolderIds: [],
                activeTagIds: Array.isArray(actionCtx.searchpanel_default_tag_ids)
                    ? [...actionCtx.searchpanel_default_tag_ids]
                    : [],
                tags: [],
                partners: [],
                users: [],
                groups: [],
                companies: [],
                selectedIds: [],
                focusedId: null,
                previewId: null,
                searchQuery: "",
                rightPanelOpen: panelOpen,
                isMobile:
                    typeof window !== "undefined" &&
                    Boolean(window.matchMedia && window.matchMedia("(max-width: 767.98px)").matches),
                mobilePanelOpen: false,
                mobileSidebarOpen: false,
                dropState: "", // "", "active", "forbidden"
                showExtraCols: false,
            });

            onWillStart(async () => {
                if (!this.ws.noShortcuts && this._hasNoShortcutsFacet(this.env.searchModel)) {
                    this.ws.noShortcuts = true;
                }
                const params = new URLSearchParams(window.location.search);
                const docToken = params.get("doc_token") || null;
                const ctxFolder =
                    this._initialActionCtx?.searchpanel_default_user_folder_id ??
                    this.props.context?.default_folder_id ??
                    null;
                await this.loadWorkspace({
                    folderKey: ctxFolder !== null && ctxFolder !== false ? ctxFolder : null,
                    token: docToken,
                    initial: ctxFolder === null || ctxFolder === false,
                });
                if (typeof ctxFolder === "number") {
                    const byId = new Map((this.ws.folderTree || []).map((f) => [f.id, f]));
                    let cur = byId.get(ctxFolder);
                    while (cur && cur.parent_id) {
                        if (!this.ws.expandedFolderIds.includes(cur.parent_id)) {
                            this.ws.expandedFolderIds.push(cur.parent_id);
                        }
                        cur = byId.get(cur.parent_id);
                    }
                }
            });

            onMounted(() => {
                this._dragDocId = null;
            });
        }

        get allItems() {
            return [...this.ws.subfolders, ...this.ws.files];
        }

        get companyFolders() {
            return this.ws.folderTree.filter((f) => f.root === "COMPANY" && !f.parent_id);
        }

        get myDriveFolders() {
            return this.ws.folderTree.filter((f) => f.root === "MY" && !f.parent_id);
        }

        getChildFolders(parentId) {
            return this.ws.folderTree.filter((f) => f.parent_id === parentId);
        }

        isFolderExpanded(folderId) {
            return this.ws.expandedFolderIds.includes(folderId);
        }

        toggleFolderExpand(folderId) {
            if (this.ws.expandedFolderIds.includes(folderId)) {
                this.ws.expandedFolderIds = this.ws.expandedFolderIds.filter((id) => id !== folderId);
            } else {
                this.ws.expandedFolderIds = [...this.ws.expandedFolderIds, folderId];
            }
        }

        get primaryPinnedActions() {
            return this.activePinnedActions.slice(0, 1);
        }

        get overflowPinnedActions() {
            return this.activePinnedActions.slice(1);
        }

        get selectedDocs() {
            const set = new Set(this.ws.selectedIds);
            return this.allItems.filter((item) => set.has(item.id));
        }

        get focusedDoc() {
            if (this.ws.focusedId) {
                const found = this.allItems.find((i) => i.id === this.ws.focusedId);
                if (found) {
                    return found;
                }
            }
            if (this.ws.selectedIds.length) {
                const lastId = this.ws.selectedIds[this.ws.selectedIds.length - 1];
                const found = this.allItems.find((i) => i.id === lastId);
                if (found) {
                    return found;
                }
            }
            return this.ws.activeFolder || null;
        }

        get previewDoc() {
            if (!this.ws.previewId) {
                return null;
            }
            return this.ws.files.find((f) => f.id === this.ws.previewId) || null;
        }

        get previewIndex() {
            if (!this.ws.previewId) {
                return -1;
            }
            return this.ws.files.findIndex((f) => f.id === this.ws.previewId);
        }

        get activePinnedActions() {
            if (this.ws.pinnedActions.length) {
                return this.ws.pinnedActions;
            }
            const focus = this.focusedDoc;
            return focus && focus.pinned_actions ? focus.pinned_actions : [];
        }

        get isWritableFolder() {
            return Boolean(
                this.ws.activeFolder && this.ws.activeFolder.user_permission === "edit"
            );
        }

        get canDragRecords() {
            if (window.matchMedia && window.matchMedia("(max-width: 767px)").matches) {
                return false;
            }
            if (this.ws.folderKey === "TRASH") {
                return false;
            }
            return !(
                this.ws.noShortcuts ||
                this.ws.spreadsheetsOnly ||
                this.ws.activeTagIds.length ||
                (this.ws.searchQuery || "").trim()
            );
        }

        async loadWorkspace({ folderKey = null, token = null, initial = false } = {}) {
            this.ws.loading = true;
            let key = folderKey !== null ? folderKey : this.ws.folderKey;
            const data = await this.orm.call("documents.document", "get_workspace_data", [], {
                folder_key: key,
                search_query: this.ws.searchQuery || "",
                search_field: this.ws.searchField || null,
                no_shortcuts: Boolean(this.ws.noShortcuts),
                spreadsheets_only: Boolean(this.ws.spreadsheetsOnly),
                tag_ids: this.ws.activeTagIds.length ? this.ws.activeTagIds : null,
                token,
            });

            // On initial open with no deep-link token, jump straight into Company -> Inbox when present
            if (initial && !token && data.folder_key === "COMPANY") {
                const inbox = (data.folder_tree || []).find(
                    (f) => f.root === "COMPANY" && !f.parent_id && f.name === "Inbox"
                );
                if (inbox) {
                    return this.loadWorkspace({ folderKey: inbox.id, initial: false });
                }
            }

            this.ws.folderKey = data.folder_key;
            if (this.env.config) {
                this.env.config.documentsActiveFolderKey = data.folder_key;
            }
            this.ws.isInternalUser = Boolean(data.is_internal_user);
            this.ws.spreadsheetEnabled = Boolean(data.spreadsheet_enabled);
            this.ws.activeFolder = data.active_folder || null;
            this.ws.breadcrumbs = data.breadcrumbs || [];
            this.ws.folderTree = data.folder_tree || [];
            this.ws.subfolders = data.subfolders || [];
            this.ws.files = data.files || [];
            this._queueDocumentThumbnails();
            this.ws.totalCount = data.total_count || 0;
            this.ws.pinnedActions = data.pinned_actions || [];
            this.ws.allEmbeddedActions = data.all_embedded_actions || [];
            this.ws.searchFields = data.search_fields || [];
            if (this.ws.activeFolder) {
                const expandSet = new Set(this.ws.expandedFolderIds);
                for (const bc of this.ws.breadcrumbs) {
                    if (typeof bc.key === "number") {
                        expandSet.add(bc.key);
                    }
                }
                if (this.ws.activeFolder.id) {
                    expandSet.add(this.ws.activeFolder.id);
                }
                this.ws.expandedFolderIds = [...expandSet];
            }
            this.ws.tags = data.tags || [];
            this.ws.partners = data.partners || [];
            this.ws.users = data.users || [];
            this.ws.groups = data.groups || [];
            this.ws.companies = data.companies || [];

            const validIds = new Set(this.allItems.map((i) => i.id));
            this.ws.selectedIds = this.ws.selectedIds.filter((id) => validIds.has(id));
            if (data.focus_doc_id && validIds.has(data.focus_doc_id)) {
                this.ws.selectedIds = [data.focus_doc_id];
                this.ws.focusedId = data.focus_doc_id;
            } else if (this.ws.focusedId && !validIds.has(this.ws.focusedId)) {
                this.ws.focusedId = null;
            }
            if (this.ws.previewId && !validIds.has(this.ws.previewId)) {
                this.ws.previewId = null;
            }
            this.ws.loading = false;
        }

        async selectFolder(folderKey) {
            this.ws.selectedIds = [];
            this.ws.focusedId = null;
            this.ws.previewId = null;
            this.ws.mobileSidebarOpen = false;
            await this.loadWorkspace({ folderKey });
        }

        /**
         * Issue #3: uploaded PDFs had no card thumbnail while the seeded documents did; image
         * documents get the same treatment (issue #3 follow-up). Render the first PDF page with
         * PDF.js or downscale the raster image on a canvas in the browser and persist it through
         * the existing thumbnail endpoint; only the visible page's documents without a thumbnail
         * are processed, two at a time, and each document is tried once per session.
         */
        _queueDocumentThumbnails() {
            const pending = [];
            for (const doc of this.ws.files || []) {
                if (
                    doc.has_thumbnail ||
                    !doc.access_token ||
                    !supportsThumbnailGeneration(doc) ||
                    this._thumbnailsRequested.has(doc.id)
                ) {
                    continue;
                }
                this._thumbnailsRequested.add(doc.id);
                pending.push(doc);
                if (pending.length >= 24) {
                    break;
                }
            }
            if (!pending.length) {
                return;
            }
            const worker = async () => {
                while (pending.length) {
                    const doc = pending.shift();
                    try {
                        await generateDocumentThumbnail(doc);
                    } catch (error) {
                        // A thumbnail is best-effort; keep the generic file icon on failure.
                        console.warn("Documents thumbnail generation failed:", doc.id, error);
                    }
                }
            };
            Promise.all([worker(), worker()]).catch(() => {});
        }

        switchViewMode(mode) {
            this.ws.viewMode = mode;
            if (mode === "kanban" || mode === "list") {
                browser.localStorage.setItem(PREF_VIEW_KEY, mode);
            }
        }

        toggleRightPanel() {
            if (this.ws.isMobile) {
                this.ws.mobilePanelOpen = !this.ws.mobilePanelOpen;
                return;
            }
            this.ws.rightPanelOpen = !this.ws.rightPanelOpen;
            browser.localStorage.setItem(PREF_PANEL_KEY, this.ws.rightPanelOpen ? "1" : "0");
        }

        closeRightPanel() {
            if (this.ws.isMobile) {
                this.ws.mobilePanelOpen = false;
                return;
            }
            this.ws.rightPanelOpen = false;
            browser.localStorage.setItem(PREF_PANEL_KEY, "0");
        }

        fileTypeIcon(doc) {
            const ext = (doc.file_extension || "").toLowerCase();
            if (["xls", "xlsx", "ods", "csv"].includes(ext)) {
                return "table_chart";
            }
            if (["zip", "rar", "7z", "tar", "gz"].includes(ext)) {
                return "archive";
            }
            if (["ppt", "pptx", "odp"].includes(ext)) {
                return "movie";
            }
            if (["jpg", "jpeg", "png", "gif", "webp", "svg", "bmp", "tiff"].includes(ext)) {
                return "image";
            }
            if (["txt", "md", "log", "rtf"].includes(ext)) {
                return "article";
            }
            if (["doc", "docx", "odt"].includes(ext)) {
                return "description";
            }
            if (["mp3", "wav", "ogg", "m4a", "mp4", "mov", "avi", "mkv", "webm"].includes(ext)) {
                return "play_circle";
            }
            return "description";
        }

        fileTypeLabel(doc) {
            const ext = (doc.file_extension || "").toUpperCase();
            if (ext) {
                return ext.length > 5 ? ext.slice(0, 4) : ext;
            }
            if (doc.type === "url") {
                return "URL";
            }
            return "FILE";
        }

        isSelected(docId) {
            return this.ws.selectedIds.includes(docId);
        }

        onCardBodyClick(doc, ev) {
            const multi = ev.ctrlKey || ev.metaKey || ev.shiftKey;
            if (multi) {
                if (this.ws.selectedIds.includes(doc.id)) {
                    this.ws.selectedIds = this.ws.selectedIds.filter((id) => id !== doc.id);
                } else {
                    this.ws.selectedIds = [...this.ws.selectedIds, doc.id];
                }
                this.ws.focusedId = doc.id;
            } else {
                this.ws.selectedIds = [doc.id];
                this.ws.focusedId = doc.id;
            }
        }

        toggleRowCheckbox(doc, ev) {
            ev.stopPropagation();
            if (this.ws.selectedIds.includes(doc.id)) {
                this.ws.selectedIds = this.ws.selectedIds.filter((id) => id !== doc.id);
            } else {
                this.ws.selectedIds = [...this.ws.selectedIds, doc.id];
                this.ws.focusedId = doc.id;
            }
        }

        toggleSelectAll(ev) {
            if (ev.target.checked) {
                this.ws.selectedIds = this.allItems.map((i) => i.id);
            } else {
                this.ws.selectedIds = [];
            }
        }

        clearSelection() {
            this.ws.selectedIds = [];
            this.ws.focusedId = null;
        }

        onPreviewClick(doc, ev) {
            ev.stopPropagation();
            if (doc.type === "folder") {
                this.selectFolder(doc.id);
                return;
            }
            if (doc.type === "request") {
                this.triggerUpload(doc.id);
                return;
            }
            if (doc.type === "url" && doc.url) {
                window.open(doc.url, "_blank", "noopener");
                return;
            }
            this.ws.selectedIds = [doc.id];
            this.ws.focusedId = doc.id;
            this.ws.previewId = doc.id;
        }

        closePreview() {
            this.ws.previewId = null;
        }

        prevPreview() {
            const idx = this.previewIndex;
            if (idx > 0) {
                const prev = this.ws.files[idx - 1];
                this.ws.previewId = prev.id;
                this.ws.selectedIds = [prev.id];
                this.ws.focusedId = prev.id;
            }
        }

        nextPreview() {
            const idx = this.previewIndex;
            if (idx >= 0 && idx < this.ws.files.length - 1) {
                const nxt = this.ws.files[idx + 1];
                this.ws.previewId = nxt.id;
                this.ws.selectedIds = [nxt.id];
                this.ws.focusedId = nxt.id;
            }
        }

        async toggleStar(doc, ev) {
            if (ev) {
                ev.stopPropagation();
            }
            await this.orm.call("documents.document", "toggle_favorited", [[doc.id]]);
            await this.loadWorkspace();
        }

        triggerUpload(replaceDocId = null) {
            if (!replaceDocId && !this.isWritableFolder) {
                this.notification.add(
                    _t("Select a writable folder before uploading files."),
                    { type: "warning" }
                );
                return;
            }
            const inp = document.createElement("input");
            inp.type = "file";
            inp.multiple = !replaceDocId;
            inp.onchange = async () => {
                if (!inp.files?.length) {
                    return;
                }
                await this.uploadFiles(inp.files, replaceDocId);
            };
            inp.click();
        }

        async uploadFiles(fileList, replaceDocId = null) {
            const fd = new FormData();
            for (const f of fileList) {
                fd.append("ufile", f);
            }
            if (replaceDocId) {
                fd.append("document_id", String(replaceDocId));
            } else if (this.ws.activeFolder) {
                fd.append("folder_id", String(this.ws.activeFolder.id));
            }
            const resp = await fetch("/documents/upload/", {
                method: "POST",
                body: fd,
                credentials: "same-origin",
            });
            if (resp.ok) {
                this.notification.add(_t("File uploaded."), { type: "success" });
                await this.loadWorkspace();
            } else {
                this.notification.add(_t("Upload failed."), { type: "danger" });
            }
        }

        onDragOverCenter(ev) {
            ev.preventDefault();
            this.ws.dropState = this.isWritableFolder ? "active" : "forbidden";
        }

        onDragLeaveCenter(ev) {
            if (!ev.currentTarget.contains(ev.relatedTarget)) {
                this.ws.dropState = "";
            }
        }

        async onDropCenter(ev) {
            ev.preventDefault();
            this.ws.dropState = "";
            if (!this.isWritableFolder) {
                this.notification.add(
                    _t("You cannot upload into this virtual or read-only folder."),
                    { type: "warning" }
                );
                return;
            }
            if (ev.dataTransfer?.files?.length) {
                await this.uploadFiles(ev.dataTransfer.files);
            }
        }

        onDragStartDoc(doc, ev) {
            this._dragDocId = doc.id;
            ev.dataTransfer.effectAllowed = "copyMove";
            ev.dataTransfer.setData("text/plain", String(doc.id));
        }

        async onDropOnFolder(folderId, ev) {
            ev.preventDefault();
            const docId = this._dragDocId || Number(ev.dataTransfer.getData("text/plain"));
            this._dragDocId = null;
            if (!docId || docId === folderId) {
                return;
            }
            if (ev.ctrlKey) {
                await this.orm.call(
                    "documents.document",
                    "action_create_shortcut",
                    [[docId], folderId]
                );
                this.notification.add(_t("Shortcut created."), { type: "success" });
                await this.loadWorkspace();
                return;
            }
            const res = await this.orm.call(
                "documents.document",
                "action_move_folder",
                [[docId], folderId],
                { force: false }
            );
            if (res && res.needs_confirmation) {
                this.dialog.add(ConfirmationDialog, {
                    title: _t("Confirm Access Rights Change"),
                    body: res.message,
                    confirmLabel: _t("Move"),
                    confirm: async () => {
                        await this.orm.call(
                            "documents.document",
                            "action_move_folder",
                            [[docId], folderId],
                            { force: true }
                        );
                        await this.loadWorkspace();
                    },
                    cancel: () => {},
                });
            } else {
                await this._notifyMoveResult(docId, folderId);
            }
        }

        async _notifyMoveResult(docId, folderId) {
            try {
                const target = this.ws.folderTree.find((f) => f.id === folderId);
                this.notification.add(
                    _t("1 document moved to %(folder)s.", {
                        folder: target ? target.name : _t("the destination folder"),
                    }),
                    { type: "success" }
                );
            } catch {
                // ignore
            }
            await this.loadWorkspace();
        }

        openRequestModal() {
            const ctx = {};
            if (this.ws.activeFolder) {
                ctx.default_folder_id = this.ws.activeFolder.id;
            }
            this.action.doAction("documents.action_request_form", {
                additionalContext: ctx,
                onClose: () => this.loadWorkspace(),
            });
        }

        openNewFolderModal() {
            const ctx = { default_type: "folder" };
            if (this.ws.activeFolder) {
                ctx.default_folder_id = this.ws.activeFolder.id;
            }
            this.action.doAction("documents.action_folder_form", {
                additionalContext: ctx,
                onClose: () => this.loadWorkspace(),
            });
        }

        openNewLinkModal() {
            const ctx = { default_type: "url" };
            if (this.ws.activeFolder) {
                ctx.default_folder_id = this.ws.activeFolder.id;
            }
            this.action.doAction("documents.action_url_form", {
                additionalContext: ctx,
                onClose: () => this.loadWorkspace(),
            });
        }

        openShareDialog(doc = null) {
            const target = doc || this.focusedDoc;
            if (!target) {
                return;
            }
            this.dialog.add(DocumentsShareDialog, {
                doc: target,
                partners: this.ws.partners,
                groups: this.ws.groups,
                onSaved: () => this.loadWorkspace(),
            });
        }

        openLinkWizard(doc) {
            this.action.doAction(
                {
                    type: "ir.actions.act_window",
                    name: _t("Link to Record"),
                    res_model: "documents.link_to_record_wizard",
                    view_mode: "form",
                    views: [[false, "form"]],
                    target: "new",
                    context: { default_document_ids: [[6, 0, [doc.id]]] },
                },
                { onClose: () => this.loadWorkspace() }
            );
        }

        openLinkedRecord(doc) {
            if (!doc.res_model || !doc.res_id) {
                return;
            }
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: doc.res_model,
                res_id: doc.res_id,
                view_mode: "form",
                views: [[false, "form"]],
            });
        }

        downloadSelected(doc = null) {
            const targets = doc ? [doc] : this.selectedDocs;
            if (!targets.length) {
                return;
            }
            if (targets.length === 1 && targets[0].type === "binary") {
                window.location.href = `/documents/content/${targets[0].access_token}?download=1`;
            } else {
                const ids = targets.map((d) => d.id).join(",");
                window.location.href = `/documents/zip?file_ids=${encodeURIComponent(ids)}`;
            }
        }

        async runPinnedAction(actionId) {
            const ids = this.ws.selectedIds.length
                ? this.ws.selectedIds
                : this.focusedDoc
                  ? [this.focusedDoc.id]
                  : [];
            if (!ids.length) {
                return;
            }
            const actionResult = await this.orm.call(
                "documents.document",
                "action_execute_embedded_action",
                [ids, actionId]
            );
            this.ws.previewId = null;
            this.ws.selectedIds = [];
            if (actionResult && typeof actionResult === "object" && actionResult.type) {
                await this.action.doAction(actionResult, {
                    onClose: () => this.loadWorkspace(),
                });
                return;
            }
            this.notification.add(_t("Folder action executed."), { type: "success" });
            await this.loadWorkspace();
        }

        async togglePinActionOnActiveFolder(actionId) {
            if (!this.ws.activeFolder) {
                return;
            }
            await this.orm.call("documents.document", "action_folder_embed_action", [
                [this.ws.activeFolder.id],
                actionId,
            ]);
            await this.loadWorkspace();
        }

        async runQuickAction(actionName, explicitDoc = null) {
            const docs = explicitDoc ? [explicitDoc] : this.selectedDocs;
            const ids = docs.map((d) => d.id);
            if (!ids.length) {
                return;
            }
            if (actionName === "rename") {
                const target = docs[0];
                const next = window.prompt(_t("Rename document:"), target.name);
                if (next && next.trim() && next.trim() !== target.name) {
                    await this.orm.write("documents.document", [target.id], { name: next.trim() });
                    await this.loadWorkspace();
                }
            } else if (actionName === "duplicate") {
                for (const id of ids) {
                    await this.orm.call("documents.document", "copy", [[id]]);
                }
                await this.loadWorkspace();
            } else if (actionName === "shortcut") {
                await this.orm.call("documents.document", "action_create_shortcut", [ids]);
                this.notification.add(_t("Shortcut created."), { type: "success" });
                await this.loadWorkspace();
            } else if (actionName === "star") {
                await this.orm.call("documents.document", "toggle_favorited", [ids]);
                await this.loadWorkspace();
            } else if (actionName === "lock") {
                await this.orm.call("documents.document", "toggle_lock", [ids]);
                await this.loadWorkspace();
            } else if (actionName === "copy_link") {
                const links = docs
                    .map((d) => d.access_url || `${window.location.origin}/odoo/documents/${d.access_token}`)
                    .join("\n");
                try {
                    if (navigator.clipboard) {
                        await navigator.clipboard.writeText(links);
                    }
                } catch {
                    // ignore headless clipboard errors
                }
                this.notification.add(_t("Link(s) copied."), { type: "success" });
            } else if (actionName === "move") {
                this.action.doAction(
                    {
                        type: "ir.actions.act_window",
                        name: _t("Move Documents"),
                        res_model: "documents.operation",
                        view_mode: "form",
                        views: [[false, "form"]],
                        target: "new",
                        context: {
                            default_operation: "move",
                            default_document_ids: [[6, 0, ids]],
                        },
                    },
                    { onClose: () => this.loadWorkspace() }
                );
            } else if (actionName === "replace") {
                this.triggerUpload(ids[0]);
            } else if (actionName === "trash") {
                await this.orm.call("documents.document", "action_archive", [ids]);
                this.ws.previewId = null;
                this.ws.selectedIds = [];
                this.notification.add(_t("Moved to Trash."), { type: "info" });
                await this.loadWorkspace();
            } else if (actionName === "restore") {
                await this.orm.call("documents.document", "action_unarchive", [ids]);
                this.ws.selectedIds = [];
                this.notification.add(_t("Restored from Trash."), { type: "success" });
                await this.loadWorkspace();
            } else if (actionName === "purge") {
                this.dialog.add(ConfirmationDialog, {
                    title: _t("Delete Permanently"),
                    body: _t("Are you sure you want to permanently delete the selected items?"),
                    confirmLabel: _t("Delete"),
                    confirm: async () => {
                        await this.orm.unlink("documents.document", ids);
                        this.ws.selectedIds = [];
                        await this.loadWorkspace();
                    },
                    cancel: () => {},
                });
            }
        }

        async onSearchInput(ev) {
            this.ws.searchQuery = ev.target.value;
            this.ws.searchDropdownOpen = Boolean((this.ws.searchQuery || "").trim());
            await this.loadWorkspace();
        }

        async pickSearchField(fieldName, fieldLabel) {
            this.ws.searchField = fieldName;
            this.ws.searchFieldLabel = fieldLabel;
            this.ws.searchDropdownOpen = false;
            await this.loadWorkspace();
        }

        async clearSearchField() {
            this.ws.searchField = null;
            this.ws.searchFieldLabel = "";
            await this.loadWorkspace();
        }

        async clearNoShortcuts() {
            this.ws.noShortcuts = false;
            await this.loadWorkspace();
        }

        async toggleSpreadsheetsFilter() {
            this.ws.spreadsheetsOnly = !this.ws.spreadsheetsOnly;
            await this.loadWorkspace();
        }

        get canDownloadSelection() {
            const docs = this.selectedDocs;
            return Boolean(docs.length && !docs.some((d) => d.handler === "spreadsheet"));
        }

        get canReplaceSelection() {
            const docs = this.selectedDocs;
            return Boolean(docs.length === 1 && docs[0].has_versioning !== false);
        }

        get singleLiveSpreadsheet() {
            const docs = this.selectedDocs;
            if (docs.length === 1 && docs[0].handler === "spreadsheet" && docs[0].active) {
                return docs[0];
            }
            return null;
        }

        get canCreateSpreadsheet() {
            if (!this.ws.spreadsheetEnabled || !this.ws.isInternalUser) {
                return false;
            }
            if (this.ws.folderKey === "TRASH" || this.ws.folderKey === "SHARED") {
                return false;
            }
            if (this.ws.activeFolder) {
                return this.ws.activeFolder.user_permission === "edit";
            }
            return true;
        }

        async openNewSpreadsheetModal() {
            // Overridden by documents_spreadsheet workspace patch
        }

        async freezeAndShareSelected() {
            // Overridden by documents_spreadsheet workspace patch
        }
    };
}

export const documentsKanbanView = {
    ...kanbanView,
    Controller: makeDocumentsWorkspaceController(KanbanController, "kanban"),
};

export const documentsListView = {
    ...listView,
    Controller: makeDocumentsWorkspaceController(ListController, "list"),
};

export const documentsActivityView = {
    ...listView,
    Controller: makeDocumentsWorkspaceController(ListController, "activity"),
};

registry.category("views").add("documents_kanban", documentsKanbanView);
registry.category("views").add("documents_list", documentsListView);
registry.category("views").add("documents_activity", documentsActivityView);

// Client Action: Restore user's preferred Documents view (Kanban or List)
export class DocumentsPreferenceAction extends Component {
    static template = "documents.DocumentsPreferencePlaceholder";
    props = useProps();

    setup() {
        const actionService = useService("action");
        onWillStart(async () => {
            const pref = browser.localStorage.getItem(PREF_VIEW_KEY) || "kanban";
            const viewType = pref === "list" ? "list" : "kanban";
            await actionService.doAction("documents.document_action", {
                clearBreadcrumbs: true,
                viewType,
            });
        });
    }
}

registry.category("actions").add("document_action_preference", DocumentsPreferenceAction);
