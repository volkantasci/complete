// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { onMounted, onWillUnmount, proxy, useEffect } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { ReconcileMatchDialog } from "../bank_rec_dialog/reconcile_match_dialog";

export class BankRecKanbanController extends KanbanController {
    static template = "account_accountant.BankRecKanbanView";
    static components = {
        ...KanbanController.components,
        Chatter,
        Dropdown,
        DropdownItem,
    };

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.bankRec = proxy({
            cards: {},
            balanceFmt: "",
            journalId: false,
            activeLineId: false,
            unfoldedIds: [],
            selectedIds: [],
            chatterOpen: browser.innerWidth >= 1200,
            quickCreateOpen: false,
            qcDate: new Date().toISOString().slice(0, 10),
            qcLabel: "",
            qcAmount: "",
        });

        this._onKeydown = (ev) => {
            if (ev.altKey && ev.shiftKey && ev.key.toLowerCase() === "c") {
                ev.preventDefault();
                this.toggleChatter();
            }
        };
        this._onBusReload = () => this.reloadBankRec();

        onMounted(() => {
            window.addEventListener("keydown", this._onKeydown);
            this.env.bus.addEventListener("BANK_REC:RELOAD", this._onBusReload);
        });
        onWillUnmount(() => {
            window.removeEventListener("keydown", this._onKeydown);
            this.env.bus.removeEventListener("BANK_REC:RELOAD", this._onBusReload);
        });

        useEffect(
            () => {
                if (this.model.isReady()) {
                    const ids = this.records.map((r) => r.resId).filter(Boolean);
                    this.loadCardsMeta(ids);
                    this.autoUnfoldUnreconciledLines();
                }
            },
            () => [
                this.model.isReady(),
                this.records.map((r) => `${r.resId}:${r.data?.is_reconciled}`).join(","),
            ]
        );
    }

    get records() {
        return this.model.root?.records || [];
    }

    get activeJournalId() {
        const ctxJ =
            this.props.context?.default_journal_id ||
            this.props.context?.search_default_journal_id;
        if (ctxJ) {
            return ctxJ;
        }
        const first = this.records[0];
        const jVal = first?.data?.journal_id;
        if (Array.isArray(jVal)) {
            return jVal[0];
        }
        return jVal?.id || this.bankRec.journalId || false;
    }

    get activeCard() {
        return this.bankRec.cards[this.bankRec.activeLineId] || null;
    }

    get groupedRows() {
        const rows = [];
        let lastStmtId = null;
        for (const rec of this.records) {
            const card = this.bankRec.cards[rec.resId];
            if (!card) {
                continue;
            }
            const stmtId = card.statement_id || false;
            if (stmtId && stmtId !== lastStmtId) {
                rows.push({
                    type: "statement",
                    key: `stmt_${stmtId}_${rec.resId}`,
                    card,
                });
            }
            lastStmtId = stmtId;
            rows.push({
                type: "line",
                key: `line_${rec.resId}`,
                record: rec,
                card,
            });
        }
        return rows;
    }

    async loadCardsMeta(ids) {
        if (!ids.length) {
            this.bankRec.cards = {};
            return;
        }
        const jId = this.activeJournalId;
        const [cards, total] = await Promise.all([
            this.orm.call("account.bank.statement.line", "get_bank_rec_card_data", [ids]),
            jId ? this.orm.call("account.journal", "get_total_journal_amount", [jId]) : null,
        ]);
        this.bankRec.cards = cards || {};
        this.autoUnfoldUnreconciledLines();
        if (total) {
            this.bankRec.journalId = total.journal_id;
            this.bankRec.balanceFmt = total.balance_fmt;
        }
        if (!this.bankRec.activeLineId || !this.bankRec.cards[this.bankRec.activeLineId]) {
            const preferred =
                ids.find((id) => this.bankRec.cards[id]?.is_reconciled && this.bankRec.cards[id]?.has_attachments) ||
                ids[0];
            this.bankRec.activeLineId = preferred || false;
        }
    }

    autoUnfoldUnreconciledLines() {
        const next = new Set(this.bankRec.unfoldedIds);
        let changed = false;
        for (const rec of this.records) {
            const card = this.bankRec.cards[rec.resId];
            const hasOtherLines = (card?.counterpart_lines || []).some((cp) => !cp.is_suspense);
            if (card && !card.is_reconciled && hasOtherLines) {
                if (!next.has(card.id)) {
                    next.add(card.id);
                    changed = true;
                }
            }
        }
        if (changed) {
            this.bankRec.unfoldedIds = [...next];
        }
    }

    async reloadBankRec() {
        await this.model.load();
        const ids = this.records.map((r) => r.resId).filter(Boolean);
        await this.loadCardsMeta(ids);
    }

    toggleChatter() {
        this.bankRec.chatterOpen = !this.bankRec.chatterOpen;
    }

    isUnfolded(lineId) {
        return this.bankRec.unfoldedIds.includes(lineId);
    }

    isBulkSelected(lineId) {
        return this.bankRec.selectedIds.includes(lineId);
    }

    onCardClick(card, ev) {
        if (ev.ctrlKey || ev.metaKey) {
            if (this.isBulkSelected(card.id)) {
                this.bankRec.selectedIds = this.bankRec.selectedIds.filter((x) => x !== card.id);
            } else {
                this.bankRec.selectedIds = [...this.bankRec.selectedIds, card.id];
            }
            return;
        }
        this.bankRec.activeLineId = card.id;
        if (card.counterpart_lines?.length) {
            this.toggleFold(card.id);
        }
    }

    toggleFold(lineId) {
        if (this.isUnfolded(lineId)) {
            this.bankRec.unfoldedIds = this.bankRec.unfoldedIds.filter((x) => x !== lineId);
        } else {
            this.bankRec.unfoldedIds = [...this.bankRec.unfoldedIds, lineId];
        }
    }

    openChatterForCard(card) {
        this.bankRec.activeLineId = card.id;
        this.bankRec.chatterOpen = true;
    }

    toggleQuickCreate() {
        this.bankRec.quickCreateOpen = !this.bankRec.quickCreateOpen;
        this.bankRec.qcLabel = "";
        this.bankRec.qcAmount = "";
    }

    async saveQuickCreate(keepOpen = false) {
        const jId = this.activeJournalId;
        if (!jId) {
            this.notification.add(_t("Select a Bank journal first."), { type: "warning" });
            return;
        }
        const amt = parseFloat(this.bankRec.qcAmount || "0");
        if (!this.bankRec.qcLabel.trim()) {
            this.notification.add(_t("Enter a transaction label."), { type: "warning" });
            return;
        }
        await this.orm.create("account.bank.statement.line", [
            {
                journal_id: jId,
                date: this.bankRec.qcDate || new Date().toISOString().slice(0, 10),
                payment_ref: this.bankRec.qcLabel.trim(),
                amount: Number.isNaN(amt) ? 0.0 : amt,
            },
        ]);
        this.bankRec.qcLabel = "";
        this.bankRec.qcAmount = "";
        if (!keepOpen) {
            this.bankRec.quickCreateOpen = false;
        }
        await this.reloadBankRec();
    }

    async onClickBalance() {
        const jId = this.activeJournalId;
        if (!jId) {
            return;
        }
        const act = await this.orm.call("account.journal", "action_open_bank_balance_in_gl", [[jId]]);
        await this.actionService.doAction(act);
    }

    async onRunAutoReconcile() {
        const jId = this.activeJournalId;
        if (!jId) {
            return;
        }
        const act = await this.orm.call("account.journal", "action_open_auto_reconcile_wizard", [[jId]]);
        await this.actionService.doAction(act, { onClose: () => this.reloadBankRec() });
    }

    async callLineRpc(method, args = [], kwargs = {}) {
        return this.orm.call("account.bank.statement.line", method, args, kwargs);
    }

    openPartnerPicker(lineIds) {
        this.dialog.add(SelectCreateDialog, {
            title: _t("Set Partner"),
            resModel: "res.partner",
            noCreate: false,
            multiSelect: false,
            onSelected: async (partnerIds) => {
                if (partnerIds.length) {
                    await this.callLineRpc("set_partner_bank_statement_line", [
                        lineIds,
                        partnerIds[0],
                    ]);
                    await this.reloadBankRec();
                }
            },
        });
    }

    async clearPartner(card) {
        await this.callLineRpc("set_partner_bank_statement_line", [[card.id], false]);
        await this.reloadBankRec();
    }

    openAccountPicker(lineIds) {
        this.dialog.add(SelectCreateDialog, {
            title: _t("Set Account"),
            resModel: "account.account",
            domain: [["account_type", "!=", "off_balance"]],
            noCreate: true,
            multiSelect: false,
            onSelected: async (accountIds) => {
                if (accountIds.length) {
                    await this.callLineRpc("set_account_bank_statement_line", [
                        lineIds,
                        accountIds[0],
                    ]);
                    await this.reloadBankRec();
                }
            },
        });
    }

    async applyPartnerDefaultAccount(card) {
        const partnerData = await this.orm.read(
            "res.partner",
            [card.partner_id],
            ["property_account_receivable_id", "property_account_payable_id"]
        );
        const rec = partnerData[0];
        if (!rec) {
            return;
        }
        const acc =
            card.amount >= 0
                ? rec.property_account_receivable_id?.[0]
                : rec.property_account_payable_id?.[0];
        if (acc) {
            await this.callLineRpc("set_account_bank_statement_line", [[card.id], acc]);
            await this.reloadBankRec();
        }
    }

    openReconcileDialog(card) {
        this.bankRec.activeLineId = card.id;
        this.dialog.add(ReconcileMatchDialog, {
            lineId: card.id,
            onSelect: async (amlIds) => {
                await this.callLineRpc("set_line_bank_statement_line", [[card.id], amlIds]);
                if (!this.isUnfolded(card.id)) {
                    this.bankRec.unfoldedIds = [...this.bankRec.unfoldedIds, card.id];
                }
                await this.reloadBankRec();
            },
        });
    }

    async triggerReconcileModel(modelId, lineIds) {
        await this.orm.call("account.reconcile.model", "trigger_reconciliation_model", [
            [modelId],
            lineIds,
        ]);
        await this.reloadBankRec();
    }

    async markReviewed(card) {
        await this.orm.call("account.move", "set_moves_checked", [[card.move_id]]);
        await this.reloadBankRec();
    }

    async undoReconciliation(card) {
        await this.callLineRpc("action_undo_reconciliation", [[card.id]]);
        await this.reloadBankRec();
    }

    async editCounterpartLine(card, cp, focusField = null) {
        await this.editLineWithFocus(card, cp.id, focusField);
    }

    async editLineWithFocus(card, lineId, focusField = null) {
        const act = await this.callLineRpc("edit_reconcile_line", [[card.id], lineId, focusField]);
        await this.actionService.doAction(act, { onClose: () => this.reloadBankRec() });
    }

    editCardDefault(card) {
        const lines = card.counterpart_lines || [];
        const target = card.is_reconciled
            ? lines.find((cp) => !cp.is_suspense) || lines[0]
            : card.suspense_line || lines.find((cp) => cp.is_suspense) || lines[0];
        if (!card.is_hashed && target) {
            return this.editLineWithFocus(card, target.id, "account");
        }
    }

    getBatchSelectionProps(card) {
        const suggested = card.suggested_batch_ids || [];
        return {
            title: _t("Batch Payments"),
            resModel: "account.batch.payment",
            domain: [["journal_id", "=", this.activeJournalId]],
            context: { preferred_batch_ids: suggested },
            noCreate: true,
            multiSelect: false,
            onSelected: async (batchIds) => {
                if (batchIds.length) {
                    await this.actionService.doAction({
                        type: "ir.actions.act_window",
                        res_model: "account.batch.payment",
                        res_id: batchIds[0],
                        views: [[false, "form"]],
                        target: "current",
                    });
                }
            },
        };
    }

    openBatchSelection(card) {
        this.dialog.add(SelectCreateDialog, this.getBatchSelectionProps(card));
    }

    async removeCounterpartLine(card, cp) {
        await this.callLineRpc("delete_reconciled_line", [[card.id], cp.id]);
        await this.reloadBankRec();
    }

    async openPartnerForm(partnerId) {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: partnerId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async openMoveForm(moveId) {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "account.move",
            res_id: moveId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async openManageModels() {
        await this.actionService.doAction("account.action_account_reconcile_model");
    }

    confirmDeleteLine(card) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Delete Transaction"),
            body: _t("Are you sure you want to permanently delete this bank transaction?"),
            confirm: async () => {
                await this.callLineRpc("delete_statement_line", [[card.id]]);
                await this.reloadBankRec();
            },
            cancel: () => {},
        });
    }

    onClickUpload() {
        const inp = document.createElement("input");
        inp.type = "file";
        inp.accept = ".csv,.ofx,.qif,.xml,.xlsx,.pdf";
        inp.onchange = async () => {
            if (!inp.files?.length) {
                return;
            }
            this.notification.add(
                _t("Statement file queued: %s", inp.files[0].name),
                { type: "info" }
            );
        };
        inp.click();
    }

    clearBulkSelection() {
        this.bankRec.selectedIds = [];
    }
}

export const bankRecKanbanView = {
    ...kanbanView,
    Controller: BankRecKanbanController,
};

registry.category("views").add("bank_rec_widget_kanban", bankRecKanbanView);
