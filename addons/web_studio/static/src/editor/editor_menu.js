// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";

import { VIEW_TYPE_META } from "@web_studio/client_action/studio_icons";

const DEFAULT_EDITOR_TABS = [
    { id: "views", label: "Views", sequence: 10 },
    { id: "reports", label: "Reports", sequence: 20 },
    { id: "automations", label: "Automations", sequence: 30 },
    { id: "actions_server", label: "Actions", sequence: 40 },
    { id: "webhooks", label: "Webhooks", sequence: 50 },
    { id: "access", label: "Security", sequence: 60 },
    { id: "filters", label: "Filter Rules", sequence: 70 },
];

const tabsReg = registry.category("web_studio.editor_tabs");
for (const tab of DEFAULT_EDITOR_TABS) {
    if (!tabsReg.contains(tab.id)) {
        tabsReg.add(tab.id, tab, { sequence: tab.sequence });
    }
}

export class EditorMenu extends Component {
    static template = "web_studio.EditorMenu";

    props = useProps({
        activeTab: t.string(),
        activeViewType: t.any().optional(),
        subBreadcrumb: t.any().optional(),
        viewModes: t.array().optional(),
        reportsDisabled: t.boolean().optional(),
        modelMeta: t.any().optional(),
        showSnackbar: t.boolean().optional(),
        canUndo: t.boolean().optional(),
        canRedo: t.boolean().optional(),
        saveStatus: t.string().optional(),
        onClickRootBreadcrumb: t.function(),
        onSelectTab: t.function(),
        onSelectViewType: t.function(),
        onUndo: t.function().optional(),
        onRedo: t.function().optional(),
    });

    get rootBreadcrumbLabel() {
        const match = this.sectionTabs.find((x) => x.id === this.props.activeTab);
        return match ? match.label : "Views";
    }

    get sectionTabs() {
        const meta = this.props.modelMeta || {};
        return tabsReg.getAll().map((tab) => {
            let disabled = tab.id === "reports" && Boolean(this.props.reportsDisabled);
            let tooltip =
                tab.id === "reports" && this.props.reportsDisabled
                    ? "At least one record is required to preview and edit reports."
                    : tab.label;
            if (typeof tab.isDisabled === "function") {
                const state = tab.isDisabled(meta);
                if (state) {
                    disabled = true;
                    tooltip = typeof state === "string" ? state : tab.disabledTooltip || tooltip;
                }
            }
            return { ...tab, disabled, tooltip };
        });
    }

    get activeViewTypes() {
        const list = [...(this.props.viewModes || [])];
        if (!list.includes("search")) {
            list.push("search");
        }
        return list
            .filter((vt) => Boolean(VIEW_TYPE_META[vt]))
            .map((vt) => ({ type: vt, ...VIEW_TYPE_META[vt] }));
    }
}
