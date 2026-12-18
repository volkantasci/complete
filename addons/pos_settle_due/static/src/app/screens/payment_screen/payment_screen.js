// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";

patch(PaymentScreen.prototype, {
    get configPaymentMethods() {
        const methods = super.configPaymentMethods;
        if (this.pos.settlingInvoice || this.pos.depositMoney) {
            return methods.filter((method) => method.type !== "pay_later");
        }
        return methods;
    },

    showPaymentMethod(paymentMethod) {
        if (
            (this.pos.settlingInvoice || this.pos.depositMoney) &&
            paymentMethod.type === "pay_later"
        ) {
            return false;
        }
        return super.showPaymentMethod(paymentMethod);
    },

    get isForcedToInvoice() {
        return Boolean(this.pos.settlingInvoice) || super.isForcedToInvoice;
    },

    get isSettleDueOperation() {
        return Boolean(this.pos.settlingInvoice || this.pos.depositMoney);
    },

    get isDepositOrder() {
        return Boolean(
            this.pos.depositMoney || this.currentOrder?.uiState?.settleDueMode === "deposit"
        );
    },

    get isZeroDeposit() {
        if (!this.isDepositOrder) {
            return false;
        }
        return !(this.currentOrder.amountPaid > 0);
    },

    updateSelectedPaymentline(amount = false) {
        if (!this.isDepositOrder) {
            return super.updateSelectedPaymentline(amount);
        }
        if (!this.paymentLines.length) {
            const method = this.payment_methods_from_config[0];
            if (method) {
                this.currentOrder.addPaymentline(method);
            }
        }
        if (!this.selectedPaymentLine) {
            return;
        }
        if (amount === false) {
            const buffer = this.numberBuffer.get();
            if (buffer === null) {
                amount = null;
            } else if (buffer === "") {
                amount = 0;
            } else {
                amount = this.numberBuffer.getFloat();
            }
        }
        const payment_interface = this.selectedPaymentLine.payment_interface;
        if (
            payment_interface &&
            !["pending", "retry"].includes(this.selectedPaymentLine.getPaymentStatus())
        ) {
            return;
        }
        if (amount === null) {
            this.deletePaymentLine(this.selectedPaymentLine.uuid);
        } else {
            // Deposits are strictly positive; the synthetic line mirrors the payment total.
            this.selectedPaymentLine.setAmount(
                Math.max(0, amount),
                this.selectedPaymentLine.currency
            );
        }
    },

    async toggleIsToInvoice(...args) {
        if (this.pos.settlingInvoice) {
            return;
        }
        return super.toggleIsToInvoice(...args);
    },

    get depositModeClass() {
        return this.isDepositOrder ? "pos-settle-due-deposit-mode" : "";
    },
});