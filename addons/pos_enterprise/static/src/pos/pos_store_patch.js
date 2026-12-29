/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";

import {
    clearPendingPrepContext,
    mergePendingPrepContext,
    setPendingPrepContext,
} from "./prep_sync_context";

patch(PosStore.prototype, {
    async sendOrderInPreparation(order, opts = {}) {
        if (order && this.config.preparationDisplayCategories?.size) {
            setPendingPrepContext(order, true);
        }
        try {
            return await super.sendOrderInPreparation(order, opts);
        } catch (error) {
            if (!this.data?.network?.warningTriggered) {
                this.dialog.add(AlertDialog, {
                    title: _t("Preparation display"),
                    body: _t("Sending the order updates to the preparation display failed."),
                });
            }
            throw error;
        }
    },
    getSyncAllOrdersContext(orders, options = {}) {
        const context = super.getSyncAllOrdersContext(orders, options);
        return mergePendingPrepContext(context, orders);
    },
    async postSyncAllOrders(orders) {
        const result = await super.postSyncAllOrders(orders);
        clearPendingPrepContext(orders);
        return result;
    },
    hasDevice(opts = {}) {
        return Boolean(super.hasDevice(opts) || this.models["pos.prep.display"]?.length);
    },
});
