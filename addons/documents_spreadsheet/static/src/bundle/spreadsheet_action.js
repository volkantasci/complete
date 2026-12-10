// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onMounted } from "@odoo/owl";
import { DocumentsShareDialog } from "@documents/components/documents_share_dialog";
import { freezeOdooData, waitForDataLoaded } from "@spreadsheet/helpers/model";
import { AbstractSpreadsheetAction } from "@spreadsheet_edition/bundle/actions/abstract_spreadsheet_action";
import { router } from "@web/core/browser/router";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";

export class SpreadsheetAction extends AbstractSpreadsheetAction {
    static path = "spreadsheet";
    static displayName = _t("Spreadsheet");
    resModel = "documents.document";
    threadField = "document_id";
    breadcrumbLabel = _t("Documents");

    setup() {
        this._canSaveAsTemplate = false;
        super.setup();
        this.state.isArchived = false;
        this.state.isFrozen = false;
        this.state.isSharedExternally = false;
        this.state.deletionDelay = 30;
        this.state.canUnarchive = false;
        onMounted(() => {
            this._syncTokenAddressBar();
        });
    }

    _syncTokenAddressBar() {
        const token = this.serverData && this.serverData.access_token;
        if (!this.spreadsheetId || !token || String(token).length < 24) {
            return;
        }
        const routePatch = { resId: this.spreadsheetId, access_token: token };
        if (typeof this.props.updateActionState === "function") {
            this.props.updateActionState(routePatch);
        }
        router.replaceState(routePatch);
    }

    async _loadAndInitModel() {
        this._canSaveAsTemplate = await user.hasGroup("documents.group_documents_user");
        await super._loadAndInitModel();
        if (!this.serverData) {
            return;
        }
        this.state.isFavorited = Boolean(this.serverData.is_favorited);
        this.state.isArchived = Boolean(this.serverData.is_archived);
        this.state.isFrozen = this.serverData.handler === "frozen_spreadsheet";
        this.state.isSharedExternally = Boolean(this.serverData.is_shared_externally);
        this.state.deletionDelay = this.serverData.deletion_delay || 30;
        this.state.canUnarchive = Boolean(this.serverData.can_unarchive);
        this._syncTokenAddressBar();
    }

    getModelConfig(serverData) {
        const cfg = super.getModelConfig(serverData);
        cfg.custom = {
            ...cfg.custom,
            isSharedExternally: Boolean(serverData.is_shared_externally),
        };
        return cfg;
    }

    get isDocumentSpreadsheet() {
        return true;
    }

    get supportsNewSpreadsheet() {
        return !this.state.isFrozen && !this.state.isArchived;
    }

    get supportsSaveAsTemplate() {
        return Boolean(this._canSaveAsTemplate && !this.state.isFrozen && !this.state.isArchived);
    }

    get showFavoriteToggle() {
        return true;
    }

    get trashCountdownText() {
        return _t(
            "Items left in Trash are permanently removed %s days after archival.",
            this.state.deletionDelay || 30
        );
    }

    async toggleFavoriteSpreadsheet() {
        if (!this.spreadsheetId) {
            return;
        }
        await this.orm.call(this.resModel, "toggle_favorited", [[this.spreadsheetId]]);
        this.state.isFavorited = !this.state.isFavorited;
    }

    onBreadcrumbBack() {
        if (window.history.length > 1) {
            window.history.back();
            return;
        }
        const ctx = {};
        if (this.serverData && this.serverData.folder_id) {
            ctx.searchpanel_default_user_folder_id = this.serverData.folder_id;
        }
        this.actionService.doAction("documents.document_action", {
            additionalContext: ctx,
            clearBreadcrumbs: true,
        });
    }

    _captureCanvasThumbBase64() {
        try {
            const canvas = document.querySelector(".o-spreadsheet .o-grid canvas");
            if (!canvas || !canvas.width || !canvas.height) {
                return false;
            }
            const out = document.createElement("canvas");
            out.width = 150;
            out.height = 150;
            const ctx = out.getContext("2d");
            const side = Math.min(canvas.width, canvas.height);
            ctx.fillStyle = "#ffffff";
            ctx.fillRect(0, 0, 150, 150);
            ctx.drawImage(canvas, 0, 0, side, side, 0, 0, 150, 150);
            return out.toDataURL("image/jpeg", 0.82).split(",")[1] || false;
        } catch {
            return false;
        }
    }

    async makeCopy() {
        if (!this.model) {
            return;
        }
        const exported = this.model.exportData();
        const defaultVals = {
            name: _t("%s (Copy)", this.state.spreadsheetName || _t("Spreadsheet")),
            spreadsheet_data: JSON.stringify(exported),
        };
        if (this.serverData && this.serverData.copy_in_my_drive) {
            defaultVals.folder_id = false;
            defaultVals.owner_id = user.userId;
        }
        const created = await this.orm.call(this.resModel, "copy", [[this.spreadsheetId]], {
            default: defaultVals,
        });
        const nextId = Array.isArray(created) ? created[0] : created;
        if (nextId) {
            const act = await this.orm.call(this.resModel, "action_open_spreadsheet", [[nextId]]);
            await this.actionService.doAction(act);
        }
    }

    async saveAsTemplate() {
        if (!this.model) {
            return;
        }
        const exported = this.model.exportData();
        const thumb = this._captureCanvasThumbBase64();
        const ctx = {
            default_template_name: _t("%s - Template", this.state.spreadsheetName || _t("Spreadsheet")),
            default_spreadsheet_data: JSON.stringify(exported),
        };
        if (thumb) {
            ctx.default_thumbnail = thumb;
            ctx.default_display_thumbnail = thumb;
        }
        await this.actionService.doAction("documents_spreadsheet.save_spreadsheet_template_action", {
            additionalContext: ctx,
        });
    }

    async _refreshExternalShareState() {
        const rows = await this.orm.read(
            this.resModel,
            [this.spreadsheetId],
            ["is_shared_externally"]
        );
        const flag = Boolean(rows && rows[0] && rows[0].is_shared_externally);
        this.state.isSharedExternally = flag;
        if (this.serverData) {
            this.serverData.is_shared_externally = flag;
        }
        if (this.model) {
            this.model.dispatch("SET_EXTERNAL_SHARE_STATE", { isSharedExternally: flag });
            this.model.dispatch("EVALUATE_CELLS");
        }
    }

    async openDocumentsShare(docId = null) {
        const targetId = docId || this.spreadsheetId;
        const payload = await this.orm.call(this.resModel, "get_share_dialog_payload", [targetId]);
        this.dialogService.add(DocumentsShareDialog, {
            doc: payload.doc,
            partners: payload.partners,
            groups: payload.groups,
            onSaved: async () => {
                if (targetId === this.spreadsheetId) {
                    await this._refreshExternalShareState();
                }
            },
        });
    }

    async freezeAndShareSpreadsheet() {
        if (!this.model) {
            return;
        }
        if (this.state.isFrozen) {
            this.notification.add(
                _t("This snapshot is already frozen and cannot be frozen again."),
                { type: "warning" }
            );
            return;
        }
        await waitForDataLoaded(this.model);
        const frozenData = await freezeOdooData(this.model);
        const xlsxExport = await this.model.exportXLSX();
        const res = await this.orm.call(
            this.resModel,
            "action_freeze_and_copy",
            [[this.spreadsheetId], JSON.stringify(frozenData), (xlsxExport && xlsxExport.files) || []]
        );
        if (res && res.id) {
            await this.openDocumentsShare(res.id);
        }
    }

    async moveToTrash() {
        if (!this.spreadsheetId || this.state.isArchived) {
            return;
        }
        await this.orm.call(this.resModel, "action_archive", [[this.spreadsheetId]]);
        this.notification.add(
            _t("“%s” was moved to Trash.", this.state.spreadsheetName || _t("Spreadsheet")),
            { type: "info", sticky: false }
        );
        const ctx = {};
        if (this.serverData && this.serverData.folder_id) {
            ctx.searchpanel_default_user_folder_id = this.serverData.folder_id;
        }
        await this.actionService.doAction("documents.document_action", {
            additionalContext: ctx,
            clearBreadcrumbs: true,
        });
    }

    async restoreFromTrash() {
        if (!this.spreadsheetId || !this.state.isArchived) {
            return;
        }
        await this.orm.call(this.resModel, "action_unarchive", [[this.spreadsheetId]]);
        this.notification.add(_t("Spreadsheet restored from Trash."), { type: "success" });
        const act = await this.orm.call(this.resModel, "action_open_spreadsheet", [
            [this.spreadsheetId],
        ]);
        await this.actionService.doAction(act, { clearBreadcrumbs: false, stackPosition: "replaceCurrentAction" });
    }
}

registry
    .category("actions")
    .add("action_open_spreadsheet", SpreadsheetAction, { force: true });
