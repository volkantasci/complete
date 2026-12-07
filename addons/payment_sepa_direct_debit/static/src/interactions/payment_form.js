// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";

import { PaymentForm } from "@payment/interactions/payment_form";

patch(PaymentForm.prototype, {
    /**
     * Switch non-token SEPA Direct Debit selections to direct JSON-RPC checkout flow.
     *
     * @override
     */
    async _prepareInlineForm(providerId, providerCode, paymentOptionId, paymentMethodCode, flow) {
        if (providerCode !== "sepa_direct_debit") {
            await super._prepareInlineForm(...arguments);
            return;
        }
        if (flow === "token") {
            return;
        }
        this._setPaymentFlow("direct");
    },

    /**
     * Enforce HTML5 required validation on the inline IBAN field before creating a transaction.
     *
     * @override
     */
    async submitForm(ev) {
        const checkedRadio = this.el.querySelector('input[name="o_payment_radio"]:checked');
        if (
            checkedRadio &&
            this._getProviderCode(checkedRadio) === "sepa_direct_debit" &&
            this._getPaymentOptionType(checkedRadio) !== "token"
        ) {
            const ibanInput = this.el.querySelector("#o_sdd_iban");
            if (ibanInput && !ibanInput.reportValidity()) {
                ev.preventDefault();
                ev.stopPropagation();
                return;
            }
        }
        return super.submitForm(ev);
    },

    /**
     * Submit customer IBAN to link a draft SEPA mandate, then navigate to /payment/status.
     *
     * @override
     */
    async _processDirectFlow(providerCode, paymentOptionId, paymentMethodCode, processingValues) {
        if (providerCode !== "sepa_direct_debit") {
            await super._processDirectFlow(...arguments);
            return;
        }
        const ibanInput = this.el.querySelector("#o_sdd_iban");
        const iban = ibanInput ? ibanInput.value.trim() : "";
        try {
            await rpc("/payment/sepa_direct_debit/set_mandate", {
                reference: processingValues.reference,
                iban,
                access_token: processingValues.access_token,
            });
            window.location = "/payment/status";
        } catch (error) {
            const msg = error?.data?.message || error?.message || _t("Invalid IBAN provided.");
            this._displayErrorDialog(_t("Payment processing failed"), msg);
            this._enableButton();
        }
    },
});
