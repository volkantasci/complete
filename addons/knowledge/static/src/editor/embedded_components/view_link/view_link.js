// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import {
    getEmbeddedProps,
    StateChangeManager,
    useEmbeddedState,
} from "@html_editor/others/embedded_component_utils";
import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class EmbeddedViewLinkComponent extends Component {
    static template = "knowledge.EmbeddedViewLink";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        host: t.object(),
        name: t.string().optional(_t("View Link")),
        viewProps: t.object().optional({}),
        readonly: t.boolean().optional(false),
    });

    setup() {
        this.action = useService("action");
        this.notification = useService("notification");
        this.embeddedState =
            !this.props.readonly && this.props.host && this.env.getStateChangeManager
                ? useEmbeddedState(this.props.host)
                : proxy({ name: this.props.name, viewProps: this.props.viewProps });
    }

    get linkLabel() {
        return this.embeddedState.name || this.props.name || _t("View Link");
    }

    onOpen() {
        const vp = this.embeddedState.viewProps || this.props.viewProps || {};
        if (!vp.resModel) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: this.linkLabel,
            res_model: vp.resModel,
            views: [
                [vp.viewId || false, vp.viewType || "list"],
                [false, "form"],
            ],
            domain: vp.domain || [],
            context: vp.context || {},
            target: "current",
        });
    }

    async onCopy() {
        if (navigator.clipboard) {
            await navigator.clipboard.writeText(this.linkLabel);
        }
        this.notification.add(_t("View link copied."), { type: "success" });
    }

    onEdit() {
        const updated = window.prompt(_t("Edit view link label"), this.linkLabel);
        if (updated && updated.trim()) {
            this.embeddedState.name = updated.trim();
        }
    }

    onRemove() {
        this.props.host?.remove();
    }
}

export const viewLinkEmbedding = {
    name: "viewLink",
    Component: EmbeddedViewLinkComponent,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
    getStateChangeManager: (config) => new StateChangeManager(config),
};

export const readonlyViewLinkEmbedding = {
    name: "viewLink",
    Component: EmbeddedViewLinkComponent,
    getProps: (host) => ({ host, readonly: true, ...getEmbeddedProps(host) }),
};
