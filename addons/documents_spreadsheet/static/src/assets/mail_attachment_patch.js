// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { AttachmentList } from "@mail/core/common/attachment_list";
import { loadBundle } from "@web/core/assets";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

const OSHEET_MIME = "application/o-spreadsheet";

export async function convertSpreadsheetAttachmentsToXlsx(env, attachments, resModel, resId) {
    const sheetAtts = (attachments || []).filter((att) => att && att.mimetype === OSHEET_MIME);
    if (!sheetAtts.length) {
        return [];
    }
    const orm = env.services.orm;
    const http = env.services.http;
    const attIds = sheetAtts.map((a) => a.id).filter(Boolean);
    const docs = await orm.searchRead(
        "documents.document",
        [["attachment_id", "in", attIds]],
        ["id", "name", "attachment_id"]
    );
    await loadBundle("spreadsheet.o_spreadsheet");
    const oSpreadsheet = odoo.loader.modules.get("@odoo/o-spreadsheet");
    const modelHelpers = odoo.loader.modules.get("@spreadsheet/helpers/model");
    const dataProviderMod = odoo.loader.modules.get(
        "@spreadsheet/data_sources/odoo_data_provider"
    );
    const exportsList = [];
    for (const doc of docs) {
        const payload = await http.get(`/spreadsheet/data/documents.document/${doc.id}`);
        const provider = new dataProviderMod.OdooDataProvider(env);
        const headless = new oSpreadsheet.Model(
            payload.data || {},
            {
                mode: "readonly",
                custom: { env, orm, odooDataProvider: provider },
            },
            payload.revisions || []
        );
        await modelHelpers.waitForDataLoaded(headless);
        const xlsx = await headless.exportXLSX();
        exportsList.push({ name: doc.name, files: (xlsx && xlsx.files) || [] });
    }
    if (!exportsList.length) {
        return [];
    }
    return orm.call(
        "documents.document",
        "create_xlsx_attachment_from_spreadsheet",
        [exportsList],
        {
            res_model: resModel || false,
            res_id: resId || 0,
            unlink_attachment_ids: attIds,
        }
    );
}

patch(AttachmentList.prototype, {
    setup() {
        super.setup();
        this._dsOrm = useService("orm");
        this._dsAction = useService("action");
    },

    async onClickAttachment(attachment) {
        if (!this.props.isSelecting && attachment && attachment.mimetype === OSHEET_MIME) {
            const matched = await this._dsOrm.search(
                "documents.document",
                [["attachment_id", "=", attachment.id]],
                { limit: 1 }
            );
            if (matched && matched.length) {
                const action = await this._dsOrm.call(
                    "documents.document",
                    "action_open_spreadsheet",
                    [[matched[0]]]
                );
                await this._dsAction.doAction(action);
                return;
            }
        }
        return super.onClickAttachment(attachment);
    },
});
