// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { ResPartner } from "@mail/core/common/res_partner_model";
import { fields } from "@mail/model/export";
import { patch } from "@web/core/utils/patch";

patch(ResPartner.prototype, {
    setup() {
        super.setup(...arguments);
        this.helpdesk_tickets = fields.Many("helpdesk.ticket");
    },
});
