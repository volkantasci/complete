// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Model, helpers, stores } from "@odoo/o-spreadsheet";
import {
    Component,
    markRaw,
    onMounted,
    onWillStart,
    onWillUnmount,
    proxy,
    useListener,
    useProps,
} from "@odoo/owl";
import { SpreadsheetComponent } from "@spreadsheet/actions/spreadsheet_component";
import { createDefaultCurrency } from "@spreadsheet/currency/helpers";
import { OdooDataProvider } from "@spreadsheet/data_sources/odoo_data_provider";
import { waitForDataLoaded } from "@spreadsheet/helpers/model";
import { cookie } from "@web/core/browser/cookie";
import { router } from "@web/core/browser/router";
import { _t } from "@web/core/l10n/translation";
import { download } from "@web/core/network/download";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { initCallbackRegistry } from "../init_callbacks";
import { SpreadsheetNavbar } from "../navbar/spreadsheet_navbar";

const makeSessionId = () => helpers.UuidGenerator.uuidv4();

export class AbstractSpreadsheetAction extends Component {
    static template = "spreadsheet_edition.AbstractSpreadsheetAction";
    static components = { SpreadsheetComponent, SpreadsheetNavbar };
    static target = "fullscreen";

    props = useProps(standardActionServiceProps);

    // Subclasses override resModel and optional capability flags
    resModel = "";
    threadField = "";
    breadcrumbLabel = _t("Spreadsheets");

    setup() {
        this.orm = useService("orm");
        this.http = useService("http");
        this.actionService = useService("action");
        this.notification = useService("notification");
        this.dialogService = useService("dialog");
        this.geoJsonService = useService("geo_json_service");
        this.collabService = useService("spreadsheet_collaborative");

        this.state = proxy({
            spreadsheetName: "",
            isReadonly: false,
            isSynced: true,
            loadFailed: false,
            isPublished: true,
            isFavorited: false,
        });

        this.spreadsheetId = this._resolveSpreadsheetId();
        this.serverData = null;
        this.model = null;
        this.transportService = null;
        this._origViewportContent = null;
        this._storeProvider = null;

        useListener(window, "afterprint", () => {
            if (this.model) {
                this.model.dispatch("LOG_DATASOURCE_EXPORT", { action: "print" });
            }
        });

        useListener(window, "keydown", (ev) => {
            if (
                (ev.ctrlKey || ev.metaKey) &&
                ev.altKey &&
                String(ev.key || "").toLowerCase() === "m" &&
                !this.state.isReadonly &&
                this.model &&
                this._storeProvider
            ) {
                ev.preventDefault();
                const pos = this.model.getters.getActivePosition();
                const popStore = this._storeProvider.get(stores.CellPopoverStore);
                if (popStore) {
                    popStore.open(pos, "CellCommentPopover");
                }
            }
        });

        onWillStart(async () => {
            await this._loadAndInitModel();
        });

        onMounted(() => {
            this._patchMobileViewportMeta();
            this._openDeepLinkedThread();
        });

        onWillUnmount(() => {
            this._restoreMobileViewportMeta();
            this._saveThumbnailOnLeave();
            if (this.model) {
                this.model.leaveSession();
            }
        });
    }

    _resolveSpreadsheetId() {
        const params = (this.props.action && this.props.action.params) || {};
        const current = router.current || {};
        const stack = Array.isArray(current.actionStack) ? current.actionStack : [];
        const stackTail = stack.length ? stack[stack.length - 1] : null;
        const candidates = [
            params.spreadsheet_id,
            params.resId,
            params.active_id,
            this.props.resId,
            current.spreadsheet_id,
            current.resId,
            stackTail && stackTail.resId,
        ];
        for (const raw of candidates) {
            const parsed = Number(raw);
            if (Number.isInteger(parsed) && parsed > 0) {
                return parsed;
            }
        }
        const pathname = (window.location && window.location.pathname) || "";
        const seg = pathname.match(/\/spreadsheet(?:-template)?\/(\d+)(?:\/|$)/);
        return seg ? Number(seg[1]) : 0;
    }

    _patchMobileViewportMeta() {
        const meta = document.querySelector('meta[name="viewport"]');
        if (meta) {
            this._origViewportContent = meta.getAttribute("content") || "";
            if (!this._origViewportContent.includes("interactive-widget=resizes-content")) {
                meta.setAttribute(
                    "content",
                    `${this._origViewportContent}, interactive-widget=resizes-content`
                );
            }
        }
    }

    _restoreMobileViewportMeta() {
        if (this._origViewportContent !== null) {
            const meta = document.querySelector('meta[name="viewport"]');
            if (meta) {
                meta.setAttribute("content", this._origViewportContent);
            }
        }
    }

    async _fetchData() {
        return this.http.get(`/spreadsheet/data/${this.resModel}/${this.spreadsheetId}`);
    }

    getModelConfig(serverData) {
        const odooDataProvider = new OdooDataProvider(this.env);
        this.transportService = this.collabService.makeChannel({
            resModel: this.resModel,
            resId: this.spreadsheetId,
        });
        return {
            mode: serverData.has_write_access ? "normal" : "readonly",
            transportService: this.transportService,
            snapshotRequested: Boolean(serverData.snapshot_requested),
            client: {
                id: makeSessionId(),
                name: user.name || _t("Anonymous"),
                userId: user.userId,
            },
            defaultCurrency: createDefaultCurrency(serverData.default_currency),
            customColors: serverData.company_colors || [],
            colorScheme: cookie.get("color_scheme"),
            external: {
                geoJsonService: this.geoJsonService,
                fileStore: this._createFileStore(),
            },
            custom: {
                env: this.env,
                orm: this.orm,
                odooDataProvider,
                translationNamespace: serverData.translation_namespace,
                spreadsheetAction: this,
                resModel: this.resModel,
                resId: this.spreadsheetId,
                threadField: this.threadField || "",
                userLocale: serverData.user_locale,
            },
        };
    }

    _createFileStore() {
        const resModel = this.resModel;
        const resId = this.spreadsheetId;
        return {
            async upload(file) {
                const form = new FormData();
                form.append("image", file, file.name || "image.png");
                if (window.odoo && window.odoo.csrf_token) {
                    form.append("csrf_token", window.odoo.csrf_token);
                }
                const resp = await fetch(`/spreadsheet/${resModel}/${resId}/upload_image`, {
                    method: "POST",
                    body: form,
                    credentials: "same-origin",
                });
                if (!resp.ok) {
                    throw new Error(`Image upload failed (${resp.status})`);
                }
                const payload = await resp.json();
                return payload.url;
            },
            async delete() {
                // Server cleans up unreferenced attachments automatically
            },
        };
    }

    async _loadAndInitModel() {
        if (!this.spreadsheetId) {
            this._handleLoadFailure();
            return;
        }
        try {
            this.serverData = await this._fetchData();
        } catch {
            this._handleLoadFailure();
            return;
        }

        this.state.spreadsheetName = this.serverData.name || "";
        this.state.isReadonly = !this.serverData.has_write_access;
        if ("is_published" in this.serverData) {
            this.state.isPublished = Boolean(this.serverData.is_published);
        }

        const config = this.getModelConfig(this.serverData);
        const model = new Model(
            this.serverData.data || {},
            config,
            this.serverData.revisions || []
        );
        config.custom.odooDataProvider.addEventListener("data-source-updated", () => {
            model.dispatch("EVALUATE_CELLS");
        });

        model.on("update", this, () => {
            this._syncUrlSheetParam();
            if (model.session && typeof model.session.isFullySynchronized === "function") {
                this.state.isSynced = model.session.isFullySynchronized();
            }
        });

        markRaw(model);
        this.model = model;

        // Restore active sheet from ?sid=... URL parameter (R12)
        const urlSid = router.current && router.current.sid;
        if (urlSid && model.getters.getSheetIds().includes(urlSid)) {
            const cur = model.getters.getActiveSheetId();
            if (cur !== urlSid) {
                model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: cur, sheetIdTo: urlSid });
            }
        }

        // Execute post-open insertion callback (Pivot, List, Chart, or Link)
        const params = (this.props.action && this.props.action.params) || {};
        if (params.initCallback && !this.state.isReadonly) {
            const cbSpec = params.initCallback;
            if (cbSpec.key && initCallbackRegistry.contains(cbSpec.key)) {
                const fn = initCallbackRegistry.get(cbSpec.key);
                fn(model, cbSpec.params || {}, Boolean(params.is_new_spreadsheet));
            }
        }
    }

    _handleLoadFailure() {
        this.state.loadFailed = true;
        this.notification.add(
            _t(
                "This spreadsheet could not be opened. It may have been removed or you may lack access rights."
            ),
            { type: "info", sticky: true }
        );
        this.actionService.doAction("home");
    }

    _syncUrlSheetParam() {
        if (!this.model) {
            return;
        }
        const activeSid = this.model.getters.getActiveSheetId();
        if (activeSid && router.current && router.current.sid !== activeSid) {
            router.replaceState({ sid: activeSid });
        }
    }

    _openDeepLinkedThread() {
        const params = (this.props.action && this.props.action.params) || {};
        const threadId = params.thread_id || (router.current && router.current.thread_id);
        if (!threadId || !this.model || !this._storeProvider) {
            return;
        }
        const threads =
            (this.model.getters.getAllCommentThreads &&
                this.model.getters.getAllCommentThreads()) ||
            [];
        const target = threads.find((th) => Number(th.threadId) === Number(threadId));
        if (target) {
            const curSheet = this.model.getters.getActiveSheetId();
            if (curSheet !== target.sheetId) {
                this.model.dispatch("ACTIVATE_SHEET", {
                    sheetIdFrom: curSheet,
                    sheetIdTo: target.sheetId,
                });
            }
            this.model.selection.selectCell(target.col, target.row);
        }
    }

    registerStoreProvider(stores) {
        this._storeProvider = stores;
    }

    _saveThumbnailOnLeave() {
        if (this.state.isReadonly || !this.model || !this.spreadsheetId) {
            return;
        }
        try {
            const canvas = document.querySelector(".o-spreadsheet .o-grid canvas");
            if (!canvas || !canvas.width || !canvas.height) {
                return;
            }
            const thumbCanvas = document.createElement("canvas");
            thumbCanvas.width = 150;
            thumbCanvas.height = 150;
            const ctx = thumbCanvas.getContext("2d");
            const side = Math.min(canvas.width, canvas.height);
            ctx.fillStyle = "#ffffff";
            ctx.fillRect(0, 0, 150, 150);
            ctx.drawImage(canvas, 0, 0, side, side, 0, 0, 150, 150);
            const dataUrl = thumbCanvas.toDataURL("image/jpeg", 0.8);
            const b64 = dataUrl.split(",")[1];
            if (b64) {
                this.orm
                    .write(this.resModel, [this.spreadsheetId], { display_thumbnail: b64 })
                    .catch(() => {});
            }
        } catch {
            // Ignore canvas taint or navigation abort on unmount
        }
    }

    // ------------------------------------------------------------------
    // Host Actions invoked from Navbar / File Menu / Topbar Widgets
    // ------------------------------------------------------------------

    get canRename() {
        return Boolean(
            !this.state.isReadonly &&
                this.serverData &&
                this.serverData.writable_rec_name_field
        );
    }

    get supportsNewSpreadsheet() {
        return false;
    }

    get supportsSaveAsTemplate() {
        return false;
    }

    get supportsShare() {
        return false;
    }

    get showFavoriteToggle() {
        return false;
    }

    async toggleFavoriteSpreadsheet() {
        // Hook overridden by workbook hubs supporting starred records
    }

    async onRenameSpreadsheet(newName) {
        if (!this.canRename) {
            return;
        }
        const field = this.serverData.writable_rec_name_field;
        await this.orm.write(this.resModel, [this.spreadsheetId], { [field]: newName });
        this.state.spreadsheetName = newName;
    }

    onBreadcrumbBack() {
        if (window.history.length > 1) {
            window.history.back();
        } else {
            this.actionService.doAction("home");
        }
    }

    async makeCopy() {
        if (!this.model) {
            return;
        }
        const exported = this.model.exportData();
        const defaultName = _t("%s (Copy)", this.state.spreadsheetName || _t("Spreadsheet"));
        const newIds = await this.orm.call(this.resModel, "copy", [[this.spreadsheetId]], {
            default: {
                name: defaultName,
                spreadsheet_data: JSON.stringify(exported),
            },
        });
        const copyId = Array.isArray(newIds) ? newIds[0] : newIds;
        if (copyId) {
            const action = await this.orm.call(this.resModel, "action_open_spreadsheet", [copyId]);
            await this.actionService.doAction(action);
        }
    }

    async downloadXlsx() {
        if (!this.model) {
            return;
        }
        await waitForDataLoaded(this.model);
        const xlsxData = await this.model.exportXLSX();
        const sources = this.model.getters.getLoadedDataSources
            ? this.model.getters.getLoadedDataSources()
            : [];
        await download({
            url: "/spreadsheet/xlsx",
            data: {
                zip_name: `${this.state.spreadsheetName || "spreadsheet"}.xlsx`,
                files: new Blob([JSON.stringify(xlsxData.files)], { type: "application/json" }),
                datasources: new Blob([JSON.stringify(sources)], { type: "application/json" }),
            },
        });
    }

    downloadJson() {
        if (!this.model) {
            return;
        }
        const exported = JSON.stringify(this.model.exportData(), null, 2);
        const blob = new Blob([exported], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${this.state.spreadsheetName || "spreadsheet"}.osheet.json`;
        a.click();
        URL.revokeObjectURL(url);
    }

    async openVersionHistory() {
        await this.actionService.doAction({
            type: "ir.actions.client",
            tag: "action_open_spreadsheet_history",
            target: "fullscreen",
            params: {
                spreadsheet_id: this.spreadsheetId,
                res_model: this.resModel,
                spreadsheet_name: this.state.spreadsheetName,
            },
        });
    }

    async takeSnapshot() {
        if (!this.model || this.state.isReadonly) {
            return;
        }
        const exported = this.model.exportData();
        const nextRevId = makeSessionId();
        exported.revisionId = nextRevId;
        const serverRevId =
            (this.model.session && this.model.session.serverRevisionId) ||
            exported.revisionId;
        await this.transportService.sendMessage({
            type: "SNAPSHOT",
            version: 1,
            serverRevisionId: serverRevId,
            nextRevisionId: nextRevId,
            data: exported,
        });
        window.location.reload();
    }

    async createNewSpreadsheet() {
        const action = await this.orm.call(this.resModel, "action_open_new_spreadsheet", []);
        await this.actionService.doAction(action);
    }

    async saveAsTemplate() {
        // Hook overridden by workbook hubs supporting templates
    }

    async shareSpreadsheet() {
        return "";
    }
}
