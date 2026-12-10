// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Store } from "@mail/core/common/store_service";
import { patch } from "@web/core/utils/patch";

const INITIAL_STORE_FLAGS = Object.freeze({
    helpdesk_livechat_active: false,
    has_access_create_ticket: false,
});

patch(Store.prototype, {
    setup(...args) {
        super.setup(...args);
        Object.assign(this, INITIAL_STORE_FLAGS);
    },
});
