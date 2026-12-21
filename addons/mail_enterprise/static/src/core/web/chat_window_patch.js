// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { ChatWindow } from "@mail/core/common/chat_window";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";

patch(ChatWindow.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.env.services.home_menu) {
            const homeMenuService = "home_menu";
            this.homeMenu = useService(homeMenuService);
        }
    },
});
