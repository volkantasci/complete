// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";

import { AppCreator } from "@web_studio/app_creator/app_creator";
import { StudioHomeMenu } from "@web_studio/client_action/studio_home_menu";
import { StudioNavbar } from "@web_studio/client_action/studio_navbar";
import { StudioEditor } from "@web_studio/editor/studio_editor";

export class StudioClientAction extends Component {
    static template = "web_studio.StudioClientAction";
    static target = "fullscreen";
    static components = {
        AppCreator,
        StudioEditor,
        StudioHomeMenu,
        StudioNavbar,
    };

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
    });

    setup() {
        this.studio = useService("studio");
        this.state = proxy({ tick: 0 });
        useBus(this.env.bus, "STUDIO:MODE-CHANGED", () => {
            this.state.tick += 1;
        });

        onWillStart(() => {
            if (!this.studio.mode) {
                const paramMode =
                    this.props.action &&
                    this.props.action.params &&
                    this.props.action.params.mode;
                this.studio.state.mode = paramMode || "home_menu";
            }
        });
    }

    get activeMode() {
        void this.state.tick;
        return this.studio.mode || "home_menu";
    }
}

registry.category("actions").add("studio", StudioClientAction, { force: true });
