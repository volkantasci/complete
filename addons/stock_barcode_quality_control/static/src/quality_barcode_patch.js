// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";

patch(StockBarcodeClientAction.prototype, {
    get displayQualityChecksButton() {
        return Boolean(
            !this.isInventory &&
                !this.isClosedTransfer &&
                !this.isInByProductsMode &&
                this.state.picking &&
                this.state.picking.quality_check_todo
        );
    },

    get highlightValidateButton() {
        if (this.state.picking && this.state.picking.quality_check_todo) {
            return false;
        }
        return super.highlightValidateButton;
    },

    get displayOnDemandQualityButton() {
        return Boolean(
            !this.isInventory &&
                !this.isBatch &&
                this.resId &&
                !this.isClosedTransfer &&
                this.state.groups &&
                this.state.groups.group_user_regular
        );
    },

    get qualityCheckRpcMethod() {
        return this.isBatch ? "action_open_quality_check_wizard" : "check_quality";
    },

    async syncLinesAfterQualityCheck() {
        await this.reloadData();
        for (const row of this.state.lines) {
            if (row.check_state === "pass" || row.check_state === "fail") {
                row.demand = row.qty_done;
            }
        }
    },

    async onActionWizardClosed() {
        await this.syncLinesAfterQualityCheck();
    },

    async checkQuality() {
        if (!this.resId) {
            return;
        }
        try {
            const outcome = await this.orm.call(
                this.modelName,
                this.qualityCheckRpcMethod,
                [[this.resId]],
                { context: { barcode_view: true } }
            );
            if (outcome && typeof outcome === "object") {
                await this.action.doAction(outcome, {
                    onClose: async () => {
                        await this.syncLinesAfterQualityCheck();
                    },
                });
                return;
            }
            this.notification.add("Every quality check has already been completed.", {
                type: "info",
            });
            await this.syncLinesAfterQualityCheck();
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) || "Unable to open quality checks."
            );
        }
    },

    async onDemandQualityCheck() {
        if (!this.resId || this.isBatch) {
            return;
        }
        try {
            const outcome = await this.orm.call(
                this.modelName,
                "action_open_on_demand_quality_check",
                [[this.resId]],
                { context: { barcode_view: true } }
            );
            if (outcome && typeof outcome === "object") {
                await this.action.doAction(outcome, {
                    onClose: async () => {
                        await this.syncLinesAfterQualityCheck();
                    },
                });
            }
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) || "Unable to start an on-demand check."
            );
        }
    },
});
