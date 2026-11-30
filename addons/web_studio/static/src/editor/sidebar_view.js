// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, usePlugin, useProps } from "@odoo/owl";
import { DebugModePlugin } from "@web/core/debug_mode_plugin";

export class SidebarView extends Component {
    static template = "web_studio.SidebarView";

    props = useProps({
        viewType: t.string(),
        rootAttrs: t.object(),
        modelFields: t.object(),
        showInvisible: t.boolean().optional(),
        onToggleShowInvisible: t.function(),
        onApplyOperation: t.function(),
        onOpenViewMore: t.function(),
        onOpenXmlEditor: t.function(),
        onRestoreDefaultView: t.function(),
    });

    debugMode = usePlugin(DebugModePlugin);

    get isDebug() {
        return this.debugMode.isActive();
    }

    get rootAttrs() {
        return this.props.rootAttrs || {};
    }

    get supportsCrudToggles() {
        return ["form", "list", "kanban", "map", "gantt"].includes(this.props.viewType);
    }

    get sortableFields() {
        return Object.entries(this.props.modelFields || {})
            .filter(([, m]) => m.store && m.type !== "one2many" && m.type !== "many2many")
            .map(([name, m]) => ({ name, string: m.string || name }))
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    get groupableFields() {
        return Object.entries(this.props.modelFields || {})
            .filter(([, m]) => m.store && ["many2one", "selection", "char", "date", "datetime"].includes(m.type))
            .map(([name, m]) => ({ name, string: m.string || name }))
            .sort((a, b) => a.string.localeCompare(b.string));
    }

    get integerFields() {
        return Object.entries(this.props.modelFields || {})
            .filter(([, m]) => m.type === "integer")
            .map(([name, m]) => ({ name, string: m.string || name }));
    }

    get dateFields() {
        return Object.entries(this.props.modelFields || {})
            .filter(([, m]) => m.type === "date" || m.type === "datetime")
            .map(([name, m]) => ({ name, string: m.string || name }));
    }

    get measureFields() {
        return Object.entries(this.props.modelFields || {})
            .filter(([, m]) => m.store && ["integer", "float", "monetary"].includes(m.type))
            .map(([name, m]) => ({ name, string: m.string || name }));
    }

    get partnerFields() {
        return Object.entries(this.props.modelFields || {})
            .filter(([, m]) => m.type === "many2one" && m.relation === "res.partner")
            .map(([name, m]) => ({ name, string: m.string || name }));
    }

    isAttrEnabled(attrName) {
        const val = this.rootAttrs[attrName];
        return val !== "0" && val !== "false" && val !== false;
    }

    onToggleRootAttr(attrName, checked) {
        this.onSetRootAttr(attrName, checked ? "1" : "0");
    }

    onSetRootAttr(attrName, value) {
        const rootTag = this.props.viewType;
        this.props.onApplyOperation({
            type: "attributes",
            target: { tag: rootTag, xpath_info: `//${rootTag}` },
            new_attrs: { [attrName]: value },
        });
    }

    onAddPivotMeasure(ev) {
        const fname = ev.target.value;
        ev.target.value = "";
        if (!fname) {
            return;
        }
        this.props.onApplyOperation({
            type: "pivot_measures_fields",
            field: fname,
            field_type: "measure",
        });
    }
}
