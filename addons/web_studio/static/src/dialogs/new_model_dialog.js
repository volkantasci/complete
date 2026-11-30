// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";

import { APP_CREATOR_FEATURES } from "@web_studio/client_action/studio_icons";

export class NewModelDialog extends Component {
    static template = "web_studio.NewModelDialog";
    static components = { Dialog };

    props = useProps({
        parentMenuId: t.any().optional(),
        onCreated: t.function().optional(),
        close: t.function(),
    });

    setup() {
        const opts = {};
        for (const f of APP_CREATOR_FEATURES) {
            opts[f.key] = Boolean(f.defaultOn);
        }
        this.features = APP_CREATOR_FEATURES;
        this.state = proxy({
            name: "",
            options: opts,
            saving: false,
        });
    }

    get canSubmit() {
        return Boolean((this.state.name || "").trim());
    }

    onNameInput(ev) {
        this.state.name = ev.target.value;
    }

    toggleFeature(key) {
        this.state.options[key] = !this.state.options[key];
    }

    async onCreate() {
        this.state.saving = true;
        try {
            const res = await rpc("/web_studio/create_new_menu", {
                menu_name: this.state.name.trim(),
                parent_menu_id: this.props.parentMenuId || false,
                model_choice: "new",
                model_options: { ...this.state.options },
            });
            if (this.props.onCreated) {
                await this.props.onCreated(res);
            }
            this.props.close();
        } finally {
            this.state.saving = false;
        }
    }
}
