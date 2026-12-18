/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { whenReady } from "@odoo/owl";
import { mountComponent } from "@web/env";
import { PrepDisplay } from "@pos_enterprise/prep_display/prep_display";

whenReady(() => {
    const target = document.getElementById("pos_preparation_display_root");
    if (target) {
        mountComponent(PrepDisplay, target);
    }
});
