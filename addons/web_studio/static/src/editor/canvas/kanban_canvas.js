// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";

function readAttrs(el) {
    const out = {};
    for (const a of el.attributes || []) {
        out[a.name] = a.value;
    }
    return out;
}

export class KanbanCanvas extends Component {
    static template = "web_studio.KanbanCanvas";

    props = useProps({
        arch: t.string(),
        modelFields: t.object(),
        sampleRecord: t.any().optional(),
        selectedNode: t.any().optional(),
        onSelectNode: t.function(),
        onDropAt: t.function(),
        onAddButton: t.function(),
    });

    setup() {
        this.state = proxy({ dragOver: false });
    }

    get parsed() {
        const out = { hasAside: false, cardFields: [] };
        if (!this.props.arch) {
            return out;
        }
        const doc = new DOMParser().parseFromString(this.props.arch, "application/xml");
        if (doc.querySelector("parsererror")) {
            return out;
        }
        const card = doc.querySelector("t[t-name='card'], t[t-name='kanban-box']") || doc.documentElement;
        out.hasAside = Boolean(card.querySelector("aside"));
        const seen = new Set();
        Array.from(card.querySelectorAll("field")).forEach((fEl, idx) => {
            const attrs = readAttrs(fEl);
            const fname = attrs.name;
            if (!fname || seen.has(fname)) {
                return;
            }
            seen.add(fname);
            const meta = (this.props.modelFields || {})[fname] || {};
            out.cardFields.push({
                key: `kf_${idx}_${fname}`,
                tag: "field",
                attrs,
                label: attrs.string || meta.string || fname,
                xpath: `//templates//field[@name='${fname}']`,
            });
        });
        return out;
    }

    isSelected(xpath) {
        return Boolean(this.props.selectedNode && this.props.selectedNode.xpath === xpath);
    }

    formatCardValue(cf) {
        const rec = this.props.sampleRecord;
        if (!rec) {
            return cf.label;
        }
        const val = rec[cf.attrs.name];
        if (val === false || val === null || val === undefined || val === "") {
            return cf.label;
        }
        if (Array.isArray(val)) {
            return val.length === 2 && typeof val[1] === "string" ? val[1] : `${val.length} item(s)`;
        }
        if (typeof val === "object") {
            return val.display_name || cf.label;
        }
        return String(val);
    }

    setDragOver(val) {
        this.state.dragOver = val;
    }

    onDropCard(ev) {
        this.state.dragOver = false;
        const last = this.parsed.cardFields[this.parsed.cardFields.length - 1];
        const target = last ? last.xpath : "//templates/t[@t-name='card']/main";
        const pos = last ? "after" : "inside";
        this.props.onDropAt(target, pos, ev);
    }
}
