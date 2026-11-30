// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Model, helpers } from "@odoo/o-spreadsheet";
import { Component, markRaw, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { SpreadsheetComponent } from "@spreadsheet/actions/spreadsheet_component";
import { createDefaultCurrency } from "@spreadsheet/currency/helpers";
import { OdooDataProvider } from "@spreadsheet/data_sources/odoo_data_provider";
import { cookie } from "@web/core/browser/cookie";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { SpreadsheetNavbar } from "../navbar/spreadsheet_navbar";

const nextHistoryUuid = () => helpers.UuidGenerator.uuidv4();
const PAGE_SIZE = 20;

class RestoreVersionDialog extends Component {
    static template = "spreadsheet_edition.RestoreVersionDialog";
    static components = { Dialog };

    props = useProps({
        onRestore: t.function(),
        onFork: t.function(),
        close: t.function(),
    });

    async onConfirmRestore() {
        await this.props.onRestore();
        this.props.close();
    }

    async onConfirmFork() {
        await this.props.onFork();
        this.props.close();
    }
}

export class VersionHistoryAction extends Component {
    static template = "spreadsheet_edition.VersionHistoryAction";
    static target = "fullscreen";
    static components = {
        Dropdown,
        DropdownItem,
        SpreadsheetComponent,
        SpreadsheetNavbar,
    };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.dialogService = useService("dialog");
        this.notification = useService("notification");
        this.geoJsonService = useService("geo_json_service");

        const params = (this.props.action && this.props.action.params) || {};
        this.resModel = params.res_model || "spreadsheet.dashboard";
        this.spreadsheetId = Number(params.spreadsheet_id || 0);

        this.state = proxy({
            spreadsheetName: params.spreadsheet_name || _t("Spreadsheet"),
            revisions: [],
            visibleCount: PAGE_SIZE,
            selectedRevIndex: -1, // -1 = original data; >=0 = index in chronological revisions
            editingRevId: null,
            editingName: "",
            modelVersion: 0,
        });

        this.baseData = null;
        this.defaultCurrency = null;
        this.model = null;

        onWillStart(async () => {
            await this._loadHistory(false);
        });
    }

    async _loadHistory(fromSnapshot) {
        const res = await this.orm.call(
            this.resModel,
            "get_spreadsheet_history",
            [[this.spreadsheetId]],
            { from_snapshot: fromSnapshot }
        );
        this.state.spreadsheetName = (res && res.name) || this.state.spreadsheetName;
        this.baseData = (res && res.data) || {};
        this.defaultCurrency = res && res.default_currency;
        const revs = (res && res.revisions) || [];
        this.state.revisions = revs;
        this.state.selectedRevIndex = revs.length ? revs.length - 1 : -1;

        try {
            this._rebuildModelAt(this.state.selectedRevIndex);
        } catch {
            if (!fromSnapshot) {
                this.dialogService.add(ConfirmationDialog, {
                    title: _t("Version History"),
                    body: _t(
                        "Older archived revisions could not be replayed from initial data. Load only the changes since the latest snapshot?"
                    ),
                    confirmLabel: _t("Load recent changes"),
                    cancelLabel: _t("Back to editor"),
                    confirm: async () => {
                        await this._loadHistory(true);
                    },
                    cancel: () => this.onBackToEditor(),
                });
            } else {
                this.notification.add(
                    _t("Version history could not be reconstructed for this spreadsheet."),
                    { type: "warning" }
                );
                await this.onBackToEditor();
            }
        }
    }

    _rebuildModelAt(chronIndex) {
        let prevSheetId = null;
        let prevSelection = null;
        if (this.model) {
            prevSheetId = this.model.getters.getActiveSheetId();
            prevSelection = this.model.getters.getSelectedZone();
        }
        const slice = chronIndex >= 0 ? this.state.revisions.slice(0, chronIndex + 1) : [];
        const odooDataProvider = new OdooDataProvider(this.env);
        const config = {
            mode: "readonly",
            defaultCurrency: createDefaultCurrency(this.defaultCurrency),
            colorScheme: cookie.get("color_scheme"),
            external: { geoJsonService: this.geoJsonService },
            custom: {
                env: this.env,
                orm: this.orm,
                odooDataProvider,
                isVersionHistory: true,
            },
        };
        const model = new Model(JSON.parse(JSON.stringify(this.baseData)), config, slice);
        odooDataProvider.addEventListener("data-source-updated", () => {
            model.dispatch("EVALUATE_CELLS");
        });
        if (prevSheetId && model.getters.getSheetIds().includes(prevSheetId)) {
            const cur = model.getters.getActiveSheetId();
            if (cur !== prevSheetId) {
                model.dispatch("ACTIVATE_SHEET", { sheetIdFrom: cur, sheetIdTo: prevSheetId });
            }
            if (prevSelection) {
                model.selection.selectZone({ cell: { col: prevSelection.left, row: prevSelection.top }, zone: prevSelection });
            }
        }
        markRaw(model);
        this.model = model;
        this.state.modelVersion += 1;
    }

    get displayedRevisions() {
        const list = [];
        const total = this.state.revisions.length;
        for (let i = total - 1; i >= 0; i--) {
            list.push({
                rev: this.state.revisions[i],
                chronIndex: i,
                isLatest: i === total - 1,
            });
        }
        return list.slice(0, this.state.visibleCount);
    }

    get hasMoreRevisions() {
        return this.state.visibleCount < this.state.revisions.length;
    }

    loadMoreRevisions() {
        this.state.visibleCount += PAGE_SIZE;
    }

    formatTimestamp(ts) {
        if (!ts) {
            return "";
        }
        try {
            const dt = deserializeDateTime(ts);
            return formatDateTime(dt, { format: "MMM d, yyyy, h:mm a" });
        } catch {
            return ts;
        }
    }

    getAuthorAvatarUrl(rev) {
        const uid = rev.user && rev.user[0];
        return uid ? `/web/image/res.users/${uid}/avatar_128` : "";
    }

    onSelectRevision(chronIndex) {
        if (this.state.selectedRevIndex === chronIndex) {
            return;
        }
        this.state.selectedRevIndex = chronIndex;
        this._rebuildModelAt(chronIndex);
    }

    onEditingNameInput(ev) {
        this.state.editingName = ev.target.value;
    }

    onStartRename(ev, rev) {
        if (ev && ev.stopPropagation) {
            ev.stopPropagation();
        }
        this.state.editingRevId = rev.id;
        this.state.editingName = rev.name || "";
    }

    async onCommitRename(rev) {
        if (this.state.editingRevId !== rev.id) {
            return;
        }
        const nextName = (this.state.editingName || "").trim();
        this.state.editingRevId = null;
        if (nextName !== (rev.name || "")) {
            await this.orm.call(this.resModel, "rename_revision", [[this.spreadsheetId]], {
                revision_id: rev.id,
                name: nextName,
            });
            rev.name = nextName;
        }
    }

    onRenameKeyDown(ev, rev) {
        if (ev.key === "Enter") {
            ev.target.blur();
        } else if (ev.key === "Escape") {
            this.state.editingRevId = null;
        }
    }

    async onForkRevision(rev, chronIndex) {
        this.onSelectRevision(chronIndex);
        const snapshot = this.model.exportData();
        const action = await this.orm.call(this.resModel, "fork_history", [[this.spreadsheetId]], {
            revision_id: rev.id,
            spreadsheet_snapshot: snapshot,
            default: {
                name: _t("%s (Copy)", this.state.spreadsheetName),
            },
        });
        await this.actionService.doAction(action);
    }

    onPromptRestore(rev, chronIndex) {
        this.onSelectRevision(chronIndex);
        this.dialogService.add(RestoreVersionDialog, {
            onRestore: async () => {
                const snapshot = this.model.exportData();
                snapshot.revisionId = nextHistoryUuid();
                const action = await this.orm.call(
                    this.resModel,
                    "restore_spreadsheet_version",
                    [[this.spreadsheetId]],
                    {
                        revision_id: rev.id,
                        spreadsheet_snapshot: snapshot,
                    }
                );
                this.notification.add(_t("Spreadsheet version restored."), { type: "success" });
                await this.actionService.doAction(action);
            },
            onFork: async () => {
                await this.onForkRevision(rev, chronIndex);
            },
        });
    }

    async onBackToEditor() {
        const action = await this.orm.call(
            this.resModel,
            "action_open_spreadsheet",
            [[this.spreadsheetId]]
        );
        await this.actionService.doAction(action);
    }
}

registry
    .category("actions")
    .add("action_open_spreadsheet_history", VersionHistoryAction, { force: true });
