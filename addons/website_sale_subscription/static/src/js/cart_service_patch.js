// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { CartService as BaseCartService } from "@website_sale/js/cart_service";

const subscriptionCartServicePatch = {
    setup() {
        super.setup(...arguments);
        this.lockedPlanId = false;
    },

    async _openProductConfigurator(productTemplateId, quantity, configData, options) {
        if (configData && "locked_plan_id" in configData) {
            this.lockedPlanId = configData.locked_plan_id || false;
        }
        return super._openProductConfigurator(...arguments);
    },

    async _makeRequest(payload) {
        const nextPayload = { ...payload };
        if (this.lockedPlanId && nextPayload.plan_id === undefined) {
            nextPayload.plan_id = this.lockedPlanId;
        }
        return super._makeRequest(nextPayload);
    },
};

patch(BaseCartService.prototype, subscriptionCartServicePatch);
