// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PosOrder } from "@point_of_sale/app/models/pos_order";

patch(PosOrder.prototype, {
    initState() {
        super.initState();
        this.uiState.isSettleDue = this.uiState.isSettleDue || false;
        this.uiState.settleDueMode = this.uiState.settleDueMode || false;
    },

    get totalDue() {
        if (this.uiState?.settleDueMode === "deposit") {
            return this.currency.round(
                this.payment_ids.reduce(
                    (sum, payment) => sum + (payment.isDone() ? payment.getAmount() : 0),
                    0
                )
            );
        }
        return super.totalDue;
    },

    get isSettleDueOrder() {
        return Boolean(this.uiState?.isSettleDue);
    },

    syncSettleDueDepositPrice() {
        if (this.uiState?.settleDueMode !== "deposit") {
            return;
        }
        const total = this.currency.round(
            this.payment_ids.reduce(
                (sum, payment) => sum + (payment.isDone() ? payment.getAmount() : 0),
                0
            )
        );
        const line = this.lines[0];
        if (line) {
            line.update({ price_unit: total });
        }
    },
});