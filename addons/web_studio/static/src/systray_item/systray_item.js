// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useBus, useService } from "@web/core/utils/hooks";

export class StudioSystrayItem extends Component {
    static template = "web_studio.StudioSystrayItem";

    setup() {
        this.studio = useService("studio");
        this.action = useService("action");
        this.state = proxy({ tick: 0 });
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.tick += 1;
        });
        useBus(this.env.bus, "STUDIO:MODE-CHANGED", () => {
            this.state.tick += 1;
        });
    }

    get isVisible() {
        return Boolean(user.isSystem);
    }

    get isDisabled() {
        void this.state.tick;
        if (this.studio.loading) {
            return true;
        }
        return !this.studio.isCurrentActionEditable();
    }

    async onToggleStudio() {
        if (this.isDisabled) {
            return;
        }
        await this.studio.toggle();
    }
}

registry.category("systray").add(
    "StudioSystrayItem",
    {
        Component: StudioSystrayItem,
        isDisplayed: () => Boolean(user.isSystem),
    },
    { sequence: 1 }
);
