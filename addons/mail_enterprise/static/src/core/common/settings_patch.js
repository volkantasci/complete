// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Settings } from "@mail/core/common/settings_model";
import { patch } from "@web/core/utils/patch";

patch(Settings.prototype, {
    get color_scheme() {
        const settings =
            this.store.self_user?.res_users_settings_id ?? this.store.self_user?.settings;
        return settings?.color_scheme ?? "light";
    },
    get homemenu_config() {
        const settings =
            this.store.self_user?.res_users_settings_id ?? this.store.self_user?.settings;
        return settings?.homemenu_config ?? "";
    },
});
