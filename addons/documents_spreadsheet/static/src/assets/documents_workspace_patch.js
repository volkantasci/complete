// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { DocumentsShareDialog } from "@documents/components/documents_share_dialog";
import {
    documentsKanbanView,
    documentsListView,
} from "@documents/views/documents_workspace_views";
import { loadBundle } from "@web/core/assets";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { TemplateDialog } from "./template_dialog";

const CONVERTIBLE_MIMES = new Set([
    "text/csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/wps-office.xlsx",
]);

function isConvertibleTabularDoc(doc) {
    if (!doc || doc.handler || doc.type !== "binary") {
        return false;
    }
    const mime = (doc.mimetype || "").toLowerCase();
    const ext = (doc.file_extension || "").toLowerCase();
    return CONVERTIBLE_MIMES.has(mime) || ext === "xlsx" || ext === "csv";
}

function isSpreadsheetDoc(doc) {
    return Boolean(doc && (doc.handler === "spreadsheet" || doc.handler === "frozen_spreadsheet"));
}

export async function exportFrozenPayload(env, http, docId) {
    await loadBundle("spreadsheet.o_spreadsheet");
    const oSpreadsheet = odoo.loader.modules.get("@odoo/o-spreadsheet");
    const modelHelpers = odoo.loader.modules.get("@spreadsheet/helpers/model");
    const dataProviderMod = odoo.loader.modules.get(
        "@spreadsheet/data_sources/odoo_data_provider"
    );
    const serverPayload = await http.get(`/spreadsheet/data/documents.document/${docId}`);
    const provider = new dataProviderMod.OdooDataProvider(env);
    const headless = new oSpreadsheet.Model(
        serverPayload.data || {},
        {
            mode: "readonly",
            custom: { env, orm: env.services.orm, odooDataProvider: provider },
        },
        serverPayload.revisions || []
    );
    const frozenData = await modelHelpers.freezeOdooData(headless);
    const xlsxExport = await headless.exportXLSX();
    return {
        frozenJson: JSON.stringify(frozenData),
        xlsxFiles: (xlsxExport && xlsxExport.files) || [],
    };
}

const workspaceSpreadsheetMixin = {
    openNewSpreadsheetModal() {
        const concreteId = this.ws.activeFolder ? this.ws.activeFolder.id : false;
        this.dialog.add(TemplateDialog, {
            folderId: concreteId,
            folderKey: this.ws.folderKey,
            context: {
                default_folder_id: concreteId,
            },
        });
    },

    async onPreviewClick(doc, ev) {
        if (isSpreadsheetDoc(doc)) {
            ev.stopPropagation();
            const act = await this.orm.call(
                "documents.document",
                "action_open_spreadsheet",
                [[doc.id]]
            );
            await this.action.doAction(act);
            return;
        }
        if (isConvertibleTabularDoc(doc)) {
            ev.stopPropagation();
            if (!doc.active) {
                this.dialog.add(ConfirmationDialog, {
                    title: _t("Restore file?"),
                    body: _t(
                        "“%s” is currently in Trash. Restore it to its folder before converting it into a spreadsheet.",
                        doc.name
                    ),
                    confirmLabel: _t("Restore"),
                    cancelLabel: _t("Discard"),
                    confirm: async () => {
                        await this.orm.call("documents.document", "action_unarchive", [[doc.id]]);
                        this.notification.add(_t("File restored from Trash."), { type: "success" });
                        await this.loadWorkspace({
                            folderKey: doc.folder_id || "MY",
                        });
                    },
                    cancel: () => {},
                });
                return;
            }
            await this.action.doAction("documents_spreadsheet.import_to_spreadsheet_action", {
                additionalContext: { default_document_id: doc.id },
                onClose: () => this.loadWorkspace(),
            });
            return;
        }
        return super.onPreviewClick(doc, ev);
    },

    async freezeAndShareSelected() {
        const target = this.singleLiveSpreadsheet;
        if (!target) {
            return;
        }
        if (target.handler === "frozen_spreadsheet") {
            this.notification.add(
                _t("This snapshot is already frozen and cannot be frozen again."),
                { type: "warning" }
            );
            return;
        }
        const { frozenJson, xlsxFiles } = await exportFrozenPayload(
            this.env,
            this.env.services.http,
            target.id
        );
        const result = await this.orm.call(
            "documents.document",
            "action_freeze_and_copy",
            [[target.id], frozenJson, xlsxFiles]
        );
        await this.loadWorkspace();
        if (result && result.card) {
            this.dialog.add(DocumentsShareDialog, {
                doc: result.card,
                partners: this.ws.partners,
                groups: this.ws.groups,
                onSaved: () => this.loadWorkspace(),
            });
        }
    },
};

patch(documentsKanbanView.Controller.prototype, workspaceSpreadsheetMixin);
patch(documentsListView.Controller.prototype, workspaceSpreadsheetMixin);
