// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Message } from "@mail/core/common/message";
import { patch } from "@web/core/utils/patch";

patch(Message, {
    SHADOW_LINK_COLOR: "#017e84",
    SHADOW_LINK_HOVER_COLOR:
        "#016b70",
});
