// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PartnerList } from "@point_of_sale/app/screens/partner_list/partner_list";

patch(PartnerList.prototype, {
    setup() {
        super.setup();
        this.pos.setAllTotalDueOfPartners();
    },

    get isBalanceDisplayed() {
        return Boolean(
            this.pos.config?._due_account_move_list_view_id ||
                this.pos.config?.due_account_move_list_view_id
        );
    },

    get hasOverduePartner() {
        return Boolean(this.props.partner?.overDue);
    },

    async getNewPartners(...args) {
        const result = await super.getNewPartners(...args);
        await this.pos.setAllTotalDueOfPartners();
        return result;
    },
});