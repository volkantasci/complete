// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy, useEffect } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

export class BankRecListController extends ListController {
    static template = "account_accountant.BankRecListView";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.preview = proxy({
            cards: {},
            activeLineId: false,
            collapsed: false,
        });

        useEffect(
            () => {
                if (this.model.isReady()) {
                    const ids = (this.model.root?.records || []).map((r) => r.resId).filter(Boolean);
                    this.loadPreviewData(ids);
                }
            },
            () => [
                this.model.isReady(),
                (this.model.root?.records || []).map((r) => r.resId).join(","),
            ]
        );

        useEffect(
            () => {
                const editedId = this.model.root?.editedRecord?.resId;
                if (editedId && editedId !== this.preview.activeLineId) {
                    this.selectPreviewLine(editedId);
                }
            },
            () => [this.model.root?.editedRecord?.resId]
        );
    }

    selectPreviewLine(resId) {
        if (!resId) {
            return;
        }
        this.preview.activeLineId = resId;
        if (this.preview.cards[resId]?.main_attachment_id) {
            this.preview.collapsed = false;
        }
    }

    onListRowClick(ev) {
        const rowEl = ev.target?.closest?.("tr.o_data_row");
        if (!rowEl) {
            return;
        }
        const dataId = rowEl.dataset.id;
        const records = this.model.root?.records || [];
        let target = records.find((r) => r.id === dataId);
        if (!target) {
            const tbody = rowEl.parentElement;
            if (tbody) {
                const rows = Array.from(tbody.querySelectorAll("tr.o_data_row"));
                const idx = rows.indexOf(rowEl);
                if (idx >= 0 && idx < records.length) {
                    target = records[idx];
                }
            }
        }
        if (target?.resId) {
            this.selectPreviewLine(target.resId);
        }
    }

    async loadPreviewData(ids) {
        if (!ids.length) {
            this.preview.cards = {};
            return;
        }
        const cards = await this.orm.call("account.bank.statement.line", "get_bank_rec_card_data", [
            ids,
        ]);
        this.preview.cards = cards || {};
        if (!this.preview.activeLineId || !this.preview.cards[this.preview.activeLineId]) {
            const withPdf = ids.find((id) => this.preview.cards[id]?.main_attachment_id);
            this.preview.activeLineId = withPdf || ids[0] || false;
        }
    }

    get activeAttachment() {
        const card = this.preview.cards[this.preview.activeLineId];
        if (!card || !card.main_attachment_id) {
            return null;
        }
        const isPdf = (card.main_attachment_mimetype || "").includes("pdf");
        const url = isPdf
            ? `/web/static/lib/pdfjs/web/viewer.html?file=${encodeURIComponent(
                  `/web/content/${card.main_attachment_id}`
              )}#pagemode=none`
            : `/web/content/${card.main_attachment_id}`;
        return {
            id: card.main_attachment_id,
            name: card.main_attachment_name || _t("Attachment"),
            isPdf,
            url,
        };
    }

    async openRecord(record) {
        if (record?.resId) {
            this.preview.activeLineId = record.resId;
            this.preview.collapsed = false;
        }
        return super.openRecord(record);
    }

    togglePreview() {
        this.preview.collapsed = !this.preview.collapsed;
    }

    onClickUpload() {
        const inp = document.createElement("input");
        inp.type = "file";
        inp.accept = ".csv,.ofx,.qif,.xml,.xlsx,.pdf";
        inp.onchange = () => {
            if (inp.files?.length) {
                this.notification.add(_t("Statement file queued: %s", inp.files[0].name), {
                    type: "info",
                });
            }
        };
        inp.click();
    }
}

export const bankRecListView = {
    ...listView,
    Controller: BankRecListController,
};

registry.category("views").add("bank_rec_list", bankRecListView);
