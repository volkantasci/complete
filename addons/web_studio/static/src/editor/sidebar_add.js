// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillUpdateProps, proxy, t, usePlugin, useProps } from "@odoo/owl";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";

import { fieldBadgeForType, STUDIO_NEW_FIELDS } from "@web_studio/client_action/studio_icons";

export class SidebarAdd extends Component {
    static template = "web_studio.SidebarAdd";

    props = useProps({
        viewType: t.string(),
        modelFields: t.object(),
        presentFieldNames: t.array().optional(),
        presentKanbanComponents: t.array().optional(),
        onDragPayload: t.function(),
        onQuickInsertNewField: t.function(),
        onQuickInsertExisting: t.function(),
        onQuickInsertComponent: t.function(),
    });

    debugMode = usePlugin(DebugModePlugin);

    setup() {
        const defaultOpen = this.props.viewType === "kanban" || this.props.viewType === "search";
        this.state = proxy({
            existingOpen: defaultOpen,
            search: "",
        });
        onWillUpdateProps((nextProps) => {
            if (nextProps.viewType !== this.props.viewType) {
                this.state.existingOpen =
                    nextProps.viewType === "kanban" || nextProps.viewType === "search";
                this.state.search = "";
            }
        });
    }

    get isExistingOpen() {
        return this.state.existingOpen;
    }

    get showNewFields() {
        return this.props.viewType === "form" || this.props.viewType === "list";
    }

    get newFieldsList() {
        return STUDIO_NEW_FIELDS;
    }

    get componentsList() {
        if (this.props.viewType === "form") {
            return [
                { id: "notebook", label: "Tabs", oi: "table" },
                { id: "group", label: "Column", oi: "view_column" },
            ];
        }
        if (this.props.viewType === "kanban") {
            const present = new Set(this.props.presentKanbanComponents || []);
            const all = [
                { id: "aside", label: "Side panel", oi: "view_module" },
                { id: "footer", label: "Footer", oi: "view_list" },
                { id: "menu", label: "Menu", oi: "more_vert" },
                { id: "ribbon", label: "Ribbon", oi: "bookmark" },
                { id: "color_picker", label: "Color Picker", oi: "palette" },
            ];
            return all.filter((c) => !present.has(c.id));
        }
        if (this.props.viewType === "search") {
            return [
                { id: "filter", label: "Filter", oi: "filter_alt" },
                { id: "separator", label: "Separator", oi: "remove" },
            ];
        }
        return [];
    }

    get filteredExistingFields() {
        const present = new Set(
            this.props.viewType === "search" ? [] : this.props.presentFieldNames || []
        );
        const q = (this.state.search || "").trim().toLowerCase();
        const isDebug = this.debugMode.isActive();
        return Object.entries(this.props.modelFields || {})
            .filter(([name]) => !present.has(name))
            .map(([name, meta]) => ({
                name,
                string: meta.string || name,
                type: meta.type || "char",
                badge: fieldBadgeForType(meta.type),
            }))
            .filter((f) => {
                if (!q) {
                    return true;
                }
                return (
                    f.string.toLowerCase().includes(q) ||
                    (isDebug && f.name.toLowerCase().includes(q))
                );
            })
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    toggleExisting() {
        this.state.existingOpen = !this.state.existingOpen;
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
    }

    onDragComponent(comp, ev) {
        const payload = { kind: "component", component: comp };
        this.props.onDragPayload(payload);
        if (ev.dataTransfer) {
            ev.dataTransfer.setData("application/x-studio-drag", JSON.stringify(payload));
        }
    }

    onDragNewField(nf, ev) {
        const payload = { kind: "new_field", fieldSpec: nf };
        this.props.onDragPayload(payload);
        if (ev.dataTransfer) {
            ev.dataTransfer.setData("application/x-studio-drag", JSON.stringify(payload));
        }
    }

    onDragExistingField(ef, ev) {
        const payload = { kind: "existing_field", field: ef };
        this.props.onDragPayload(payload);
        if (ev.dataTransfer) {
            ev.dataTransfer.setData("application/x-studio-drag", JSON.stringify(payload));
        }
    }
}
