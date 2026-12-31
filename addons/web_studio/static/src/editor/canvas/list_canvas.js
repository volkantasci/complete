// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";

import { dropPositionForEvent } from "@web_studio/editor/studio_helpers";

function readAttrs(el) {
    const out = {};
    for (const a of el.attributes || []) {
        out[a.name] = a.value;
    }
    return out;
}

export class ListCanvas extends Component {
    static template = "web_studio.ListCanvas";

    props = useProps({
        arch: t.string(),
        modelFields: t.object(),
        sampleRecords: t.array().optional(),
        selectedNode: t.any().optional(),
        showInvisible: t.boolean().optional(),
        onSelectNode: t.function(),
        onDropAt: t.function(),
        onAddButton: t.function(),
    });

    setup() {
        this.state = proxy({ dragSlot: null });
    }

    get parsed() {
        const out = { headerButtons: [], columns: [] };
        if (!this.props.arch) {
            return out;
        }
        const doc = new DOMParser().parseFromString(this.props.arch, "application/xml");
        if (doc.querySelector("parsererror")) {
            return out;
        }
        const root = doc.documentElement;
        const hdr = root.querySelector("header");
        if (hdr) {
            Array.from(hdr.querySelectorAll("button")).forEach((b, idx) => {
                const attrs = readAttrs(b);
                out.headerButtons.push({
                    key: `lhb_${idx}`,
                    tag: "button",
                    attrs,
                    label: attrs.string || attrs.name || "Button",
                    xpath: attrs.name
                        ? `//header/button[@name='${attrs.name}']`
                        : `//header/button[${idx + 1}]`,
                });
            });
        }
        Array.from(root.querySelectorAll(":scope > field")).forEach((fEl, idx) => {
            const attrs = readAttrs(fEl);
            const hidden =
                attrs.column_invisible === "1" ||
                attrs.column_invisible === "True" ||
                attrs.column_invisible === "true" ||
                attrs.invisible === "1" ||
                attrs.invisible === "True" ||
                attrs.optional === "hide";
            if (hidden && !this.props.showInvisible) {
                return;
            }
            const fname = attrs.name;
            if (!fname) {
                return;
            }
            const meta = (this.props.modelFields || {})[fname] || {};
            out.columns.push({
                key: `col_${idx}_${fname}`,
                tag: "field",
                attrs,
                label: attrs.string || meta.string || fname,
                isInvisible: hidden,
                xpath: `//list/field[@name='${fname}']`,
            });
        });
        return out;
    }

    get firstColXpath() {
        const first = this.parsed.columns[0];
        return first ? first.xpath : "//list";
    }

    get sampleRows() {
        return (this.props.sampleRecords || []).slice(0, 12);
    }

    get hasAggregates() {
        return this.parsed.columns.some((c) => Boolean(c.attrs.sum || c.attrs.avg));
    }

    isSelected(xpath) {
        return Boolean(this.props.selectedNode && this.props.selectedNode.xpath === xpath);
    }

    formatCell(row, col) {
        const val = row[col.attrs.name];
        if (val === false || val === null || val === undefined) {
            return "";
        }
        if (Array.isArray(val)) {
            return val.length === 2 && typeof val[1] === "string" ? val[1] : `${val.length} item(s)`;
        }
        if (typeof val === "object") {
            return val.display_name || "";
        }
        const meta = (this.props.modelFields || {})[col.attrs.name] || {};
        if (meta.selection) {
            const found = meta.selection.find((s) => s[0] === val);
            if (found) {
                return found[1];
            }
        }
        if (typeof val === "number" && meta.type === "monetary") {
            return val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        }
        return String(val);
    }

    computeAggregate(col) {
        if (!col.attrs.sum && !col.attrs.avg) {
            return "";
        }
        const nums = this.sampleRows
            .map((r) => Number(r[col.attrs.name]))
            .filter((n) => !Number.isNaN(n));
        if (!nums.length) {
            return "";
        }
        const total = nums.reduce((a, b) => a + b, 0);
        const val = col.attrs.avg ? total / nums.length : total;
        return val.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    setDragSlot(key) {
        this.state.dragSlot = key;
    }

    clearDragSlot() {
        this.state.dragSlot = null;
    }

    /** Item 7: drag an existing column header to move the field. */
    onColDragStart(col, ev) {
        if (!col || !col.xpath) {
            return;
        }
        const payload = {
            kind: "move",
            node: { tag: "field", attrs: col.attrs || {}, xpath: col.xpath },
        };
        if (ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            ev.dataTransfer.setData("application/x-studio-drag", JSON.stringify(payload));
        }
    }

    /** Item 10: the header cell itself accepts a drop before or after the column. */
    onColDragOver(col, ev) {
        const pos = dropPositionForEvent(ev, ev.currentTarget, "x");
        this.state.dragSlot = `${col.key}_${pos}`;
    }

    onColDrop(col, ev) {
        const pos = dropPositionForEvent(ev, ev.currentTarget, "x");
        this.onDropSlot(col.xpath, pos, ev);
    }

    onDropSlot(xpath, position, ev) {
        this.state.dragSlot = null;
        this.props.onDropAt(xpath, position, ev);
    }
}
