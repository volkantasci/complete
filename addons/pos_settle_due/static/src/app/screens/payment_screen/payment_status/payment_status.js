// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PaymentScreenStatus } from "@point_of_sale/app/screens/payment_screen/payment_status/payment_status";

patch(PaymentScreenStatus.prototype, {
    get showStatus() {
        if (this.pos.depositMoney || this.order?.uiState?.settleDueMode === "deposit") {
            return false;
        }
        return super.showStatus;
    },
});