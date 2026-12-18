// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PosPayment } from "@point_of_sale/app/models/pos_payment";

patch(PosPayment.prototype, {
    setAmount(...args) {
        const result = super.setAmount(...args);
        const order = this.pos_order_id;
        if (order?.uiState?.settleDueMode === "deposit") {
            order.syncSettleDueDepositPrice();
        }
        return result;
    },
});