// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { ResPartner } from "@mail/core/common/res_partner_model";
import { fields as mailFields } from "@mail/model/export";
import { patch } from "@web/core/utils/patch";

const TICKET_COMODEL = "helpdesk.ticket";

patch(ResPartner.prototype, {
    setup(...args) {
        super.setup(...args);
        Object.assign(this, { helpdesk_tickets: mailFields.Many(TICKET_COMODEL) });
    },
});
