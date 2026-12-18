// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PartnerLine } from "@point_of_sale/app/screens/partner_list/partner_line/partner_line";

patch(PartnerLine.prototype, {
    get canSettleInvoices() {
        return Boolean(this.pos.canSettleDue && this.props.partner.totalDue > 0);
    },

    get canDepositMoney() {
        if (!this.pos.canSettleDue) {
            return false;
        }
        const methods = this.pos.config.paymentMethods || this.pos.config.payment_method_ids || [];
        return methods.some((method) => method.type === "pay_later");
    },

    settleInvoices() {
        this.props.onClickPartner(this.props.partner);
        this.pos.onClickSettleInvoices(this.props.partner);
    },

    depositMoney() {
        this.props.onClickPartner(this.props.partner);
        this.pos.onClickDepositMoney(this.props.partner);
    },
});