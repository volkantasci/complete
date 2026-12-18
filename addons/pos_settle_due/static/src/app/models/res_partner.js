// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { ResPartner } from "@point_of_sale/app/models/res_partner";

patch(ResPartner.prototype, {
    get creditLimit() {
        return this.credit_limit || 0;
    },

    get useLimit() {
        return Boolean(this.config?.company_id?.account_use_credit_limit);
    },

    get totalDue() {
        return this.total_due || 0;
    },

    get overDue() {
        if (!this.useLimit) {
            return false;
        }
        const partnerId = this.id;
        const commercialId = this.commercial_partner_id?.id || partnerId;
        const openOrders = this.models["pos.order"].filter((order) => {
            const orderPartner = order.partner_id;
            if (
                !orderPartner ||
                order.finalized ||
                order.state === "cancel" ||
                order.uiState?.isSettleDue
            ) {
                return false;
            }
            return (
                orderPartner.id === partnerId ||
                (orderPartner.commercial_partner_id?.id || orderPartner.id) === commercialId
            );
        });
        const openOrdersTotal = openOrders.reduce(
            (sum, order) => sum + (order.priceIncl || 0),
            0
        );
        return this.creditLimit > 0 && this.totalDue + openOrdersTotal > this.creditLimit;
    },
});