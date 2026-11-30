// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";

function readAttrs(el) {
    const out = {};
    for (const a of el.attributes || []) {
        out[a.name] = a.value;
    }
    return out;
}

export class SearchCanvas extends Component {
    static template = "web_studio.SearchCanvas";

    props = useProps({
        arch: t.string(),
        modelFields: t.object(),
        selectedNode: t.any().optional(),
        activeDragPayload: t.any().optional(),
        onSelectNode: t.function(),
        onDropSearch: t.function(),
    });

    get parsed() {
        const out = { filters: [], groupBys: [], fields: [] };
        if (!this.props.arch) {
            return out;
        }
        const doc = new DOMParser().parseFromString(this.props.arch, "application/xml");
        if (doc.querySelector("parsererror")) {
            return out;
        }
        const root = doc.documentElement;
        let idx = 0;
        for (const child of Array.from(root.children)) {
            idx += 1;
            const tag = child.tagName;
            const attrs = readAttrs(child);
            if (tag === "field") {
                const fname = attrs.name;
                const meta = (this.props.modelFields || {})[fname] || {};
                out.fields.push({
                    key: `sf_${idx}_${fname}`,
                    tag: "field",
                    attrs,
                    label: attrs.string || meta.string || fname,
                    xpath: `//search/field[@name='${fname}']`,
                });
            } else if (tag === "separator") {
                out.filters.push({
                    key: `sep_${idx}`,
                    tag: "separator",
                    attrs,
                    xpath: `//search/separator[${idx}]`,
                });
            } else if (tag === "filter") {
                const ctx = attrs.context || "";
                const item = {
                    key: `flt_${idx}_${attrs.name || idx}`,
                    tag: "filter",
                    attrs,
                    label: attrs.string || attrs.name || "Filter",
                    xpath: attrs.name
                        ? `//filter[@name='${attrs.name}']`
                        : `//search/filter[${idx}]`,
                };
                if (ctx.includes("group_by")) {
                    out.groupBys.push(item);
                } else {
                    out.filters.push(item);
                }
            } else if (tag === "group") {
                for (const sub of Array.from(child.querySelectorAll("filter"))) {
                    idx += 1;
                    const sAttrs = readAttrs(sub);
                    const sItem = {
                        key: `gflt_${idx}_${sAttrs.name || idx}`,
                        tag: "filter",
                        attrs: sAttrs,
                        label: sAttrs.string || sAttrs.name || "Group By",
                        xpath: sAttrs.name
                            ? `//filter[@name='${sAttrs.name}']`
                            : `//group/filter[${idx}]`,
                    };
                    if ((sAttrs.context || "").includes("group_by")) {
                        out.groupBys.push(sItem);
                    } else {
                        out.filters.push(sItem);
                    }
                }
            }
        }
        return out;
    }

    isSelected(xpath) {
        return Boolean(this.props.selectedNode && this.props.selectedNode.xpath === xpath);
    }

    isSectionDimmed(section) {
        const drag = this.props.activeDragPayload;
        if (!drag) {
            return false;
        }
        if (drag.kind === "component") {
            return section !== "filters";
        }
        if (drag.kind === "existing_field") {
            const ft = drag.field && drag.field.type;
            if (section === "filters") {
                return ft !== "date" && ft !== "datetime";
            }
            if (section === "groupby") {
                return !["many2one", "selection", "char", "date", "datetime", "boolean"].includes(ft);
            }
            return false;
        }
        return false;
    }
}
