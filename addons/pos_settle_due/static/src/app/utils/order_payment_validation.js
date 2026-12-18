// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { patch } from "@web/core/utils/patch";
import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import { ask } from "@point_of_sale/app/utils/make_awaitable_dialog";

patch(OrderPaymentValidation.prototype, {
    async validateOrder(isForceValidate) {
        if (this.pos.settlingInvoice || this.pos.depositMoney) {
            this.pos.numberBuffer.capture();
        }
        if (this.pos.settlingInvoice) {
            return await this._validateSettleInvoices(isForceValidate);
        }
        if (this.pos.depositMoney) {
            return await this._validateDepositMoney(isForceValidate);
        }
        return super.validateOrder(isForceValidate);
    },

    async _validateSettleInvoices(isForceValidate) {
        const order = this.order;
        if (order.payment_ids.some((payment) => payment.payment_method_id.type === "pay_later")) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Pay Later not allowed"),
                body: _t("Pay Later cannot be used to settle invoices."),
            });
            return false;
        }
        if (!order.payment_ids.length) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Payment required"),
                body: _t("Select a payment method to settle the invoices."),
            });
            return false;
        }
        const currency = this.pos.currency;
        const change = order.change || 0;
        if (!currency.isZero(change)) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Change not allowed"),
                body: _t("Invoice settlement requires the exact amount without change."),
            });
            return false;
        }
        const remainingDue = order.remainingDue || 0;
        if (!currency.isZero(remainingDue)) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Amount mismatch"),
                body: _t("The paid amount must equal the total due of the selected invoices."),
            });
            return false;
        }
        const totalPaid = order.payment_ids.reduce(
            (sum, payment) => sum + (payment.isDone() ? payment.getAmount() || 0 : 0),
            0
        );
        if (!(totalPaid > 0)) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Payment required"),
                body: _t("Enter a positive payment amount to settle the invoices."),
            });
            return false;
        }
        const paymentLines = this.pos._settleDuePaymentPayload(order);
        if (!paymentLines.length || paymentLines.some((line) => !(line.amount > 0))) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Payment required"),
                body: _t("Enter a positive payment amount to settle the invoices."),
            });
            return false;
        }
        try {
            await this.pos.settleDueInvoicesFromOrder(order);
        } catch (error) {
            this._showSettleDueError(error);
            return false;
        }
        const partner = order.getPartner() || this.pos.settleDuePartner;
        this.pos.notification.add(_t("Invoices settled successfully."), { type: "success" });
        this.pos.finishSettleDueOrder({ navigateBack: true });
        if (partner) {
            await this.pos.refreshTotalDueOfPartner(partner);
        }
        return true;
    },

    async _validateDepositMoney(isForceValidate) {
        const order = this.order;
        const currency = this.pos.currency;
        const total = order.payment_ids.reduce(
            (sum, payment) => sum + (payment.isDone() ? payment.getAmount() || 0 : 0),
            0
        );
        if (!(total > 0) || currency.isZero(total)) {
            this.pos.dialog.add(AlertDialog, {
                title: _t("Positive deposit required"),
                body: _t("Enter a positive amount to deposit."),
            });
            return false;
        }
        const partner = order.getPartner() || this.pos.settleDuePartner;
        const formattedAmount = this.pos.formatCurrency(total);
        const confirmed = await ask(this.pos.dialog, {
            title: _t("Confirm deposit"),
            body: _t("Deposit %s for %s?", formattedAmount, partner?.name || ""),
            confirmLabel: _t("Deposit"),
            cancelLabel: _t("Cancel"),
        });
        if (!confirmed) {
            return false;
        }
        try {
            await this.pos.depositMoneyFromOrder(order);
        } catch (error) {
            this._showSettleDueError(error);
            return false;
        }
        this.pos.notification.add(
            _t("Deposit of %s recorded successfully.", formattedAmount),
            { type: "success" }
        );
        this.pos.finishSettleDueOrder({ navigateBack: true });
        if (partner) {
            await this.pos.refreshTotalDueOfPartner(partner);
        }
        return true;
    },

    _showSettleDueError(error) {
        const body =
            error?.data?.message ||
            error?.message ||
            _t("The operation could not be completed.");
        this.pos.dialog.add(AlertDialog, {
            title: _t("Error"),
            body,
        });
    },
});