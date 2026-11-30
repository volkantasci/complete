// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";

import { StudioApprovalBadge } from "@web_studio/approval/studio_approval";

function readAttrs(el) {
    const out = {};
    for (const attr of el.attributes || []) {
        out[attr.name] = attr.value;
    }
    return out;
}

function isNodeHidden(attrs) {
    const inv = attrs.invisible;
    return inv === "1" || inv === "True" || inv === "true";
}

function parseFormArch(archXml, fieldsMap, showInvisible) {
    const empty = {
        statButtons: [],
        headerButtons: [],
        statusbar: null,
        titleField: null,
        hasAvatar: false,
        hasChatter: false,
        groupColumns: [
            { key: "g_left", xpath: "//sheet/group/group[1]", fields: [] },
            { key: "g_right", xpath: "//sheet/group/group[2]", fields: [] },
        ],
        pages: [],
    };
    if (!archXml) {
        return empty;
    }
    const parser = new DOMParser();
    const doc = parser.parseFromString(archXml, "application/xml");
    if (doc.querySelector("parsererror")) {
        return empty;
    }
    const root = doc.documentElement;
    empty.hasChatter = Boolean(root.querySelector("chatter, .oe_chatter"));
    empty.hasAvatar = Boolean(root.querySelector("field.oe_avatar, field[widget='image']"));

    // Header buttons & statusbar
    const header = root.querySelector("header");
    if (header) {
        Array.from(header.querySelectorAll("button")).forEach((btn, idx) => {
            const attrs = readAttrs(btn);
            const hidden = isNodeHidden(attrs);
            if (hidden && !showInvisible) {
                return;
            }
            const name = attrs.name || `btn_${idx}`;
            const label = attrs.string || name;
            const cls = attrs.class || "";
            empty.headerButtons.push({
                key: `hb_${idx}_${name}`,
                tag: "button",
                attrs,
                label,
                isPrimary: cls.includes("btn-primary") || cls.includes("oe_highlight"),
                isInvisible: hidden,
                xpath: attrs.name
                    ? `//header/button[@name='${attrs.name}']`
                    : `//header/button[${idx + 1}]`,
            });
        });
        const sb = header.querySelector("field[widget='statusbar']");
        if (sb) {
            const attrs = readAttrs(sb);
            empty.statusbar = {
                key: `sb_${attrs.name || "state"}`,
                tag: "field",
                attrs,
                xpath: `//header/field[@name='${attrs.name}']`,
            };
        }
    }

    // Stat buttons
    const bbox = root.querySelector("div.oe_button_box, div[name='button_box']");
    if (bbox) {
        Array.from(bbox.querySelectorAll("button")).forEach((btn, idx) => {
            const attrs = readAttrs(btn);
            const hidden = isNodeHidden(attrs);
            if (hidden && !showInvisible) {
                return;
            }
            const innerField = btn.querySelector("field");
            const label =
                attrs.string ||
                (innerField && (innerField.getAttribute("string") || innerField.getAttribute("name"))) ||
                attrs.name ||
                "Stat";
            empty.statButtons.push({
                key: `stat_${idx}`,
                tag: "button",
                attrs,
                label,
                xpath: attrs.name
                    ? `//div[@name='button_box']//button[@name='${attrs.name}']`
                    : `//div[@name='button_box']//button[${idx + 1}]`,
            });
        });
    }

    // Direct sheet group columns (excluding notebook subfields)
    const sheet = root.querySelector("sheet") || root;
    const titleEl = sheet.querySelector(".oe_title field, h1 field");
    if (titleEl) {
        const tAttrs = readAttrs(titleEl);
        const tName = tAttrs.name;
        if (tName) {
            const tMeta = fieldsMap[tName] || {};
            empty.titleField = {
                key: `title_${tName}`,
                tag: "field",
                attrs: tAttrs,
                label: tAttrs.string || tMeta.string || tName,
                isInvisible: false,
                xpath: `//field[@name='${tName}']`,
            };
        }
    }
    const notebook = sheet.querySelector("notebook");
    const notebookFields = new Set(
        notebook ? Array.from(notebook.querySelectorAll("field")) : []
    );
    const headerFields = new Set(header ? Array.from(header.querySelectorAll("field")) : []);
    const bboxFields = new Set(bbox ? Array.from(bbox.querySelectorAll("field")) : []);

    const topGroups = Array.from(sheet.querySelectorAll(":scope > group > group"));
    if (topGroups.length >= 2) {
        empty.groupColumns = topGroups.slice(0, 2).map((grp, gIdx) => {
            const gAttrs = readAttrs(grp);
            const colFields = [];
            Array.from(grp.querySelectorAll("field")).forEach((fEl, fIdx) => {
                if (notebookFields.has(fEl) || headerFields.has(fEl) || bboxFields.has(fEl)) {
                    return;
                }
                const attrs = readAttrs(fEl);
                const hidden = isNodeHidden(attrs);
                if (hidden && !showInvisible) {
                    return;
                }
                const fname = attrs.name;
                if (!fname) {
                    return;
                }
                const meta = fieldsMap[fname] || {};
                colFields.push({
                    key: `gf_${gIdx}_${fIdx}_${fname}`,
                    tag: "field",
                    attrs,
                    label: attrs.string || meta.string || fname,
                    isInvisible: hidden,
                    xpath: `//field[@name='${fname}']`,
                });
            });
            return {
                key: `grp_${gIdx}`,
                xpath: gAttrs.name
                    ? `//group[@name='${gAttrs.name}']`
                    : `//sheet/group/group[${gIdx + 1}]`,
                fields: colFields,
            };
        });
    } else {
        // Fallback: split top-level visible sheet fields into 2 columns
        const flat = [];
        Array.from(sheet.querySelectorAll("field")).forEach((fEl, fIdx) => {
            if (notebookFields.has(fEl) || headerFields.has(fEl) || bboxFields.has(fEl)) {
                return;
            }
            const attrs = readAttrs(fEl);
            const hidden = isNodeHidden(attrs);
            if (hidden && !showInvisible) {
                return;
            }
            const fname = attrs.name;
            if (!fname) {
                return;
            }
            const meta = fieldsMap[fname] || {};
            flat.push({
                key: `ff_${fIdx}_${fname}`,
                tag: "field",
                attrs,
                label: attrs.string || meta.string || fname,
                isInvisible: hidden,
                xpath: `//field[@name='${fname}']`,
            });
        });
        const half = Math.ceil(flat.length / 2);
        empty.groupColumns[0].fields = flat.slice(0, half);
        empty.groupColumns[1].fields = flat.slice(half);
    }

    // Notebook pages
    if (notebook) {
        Array.from(notebook.querySelectorAll(":scope > page")).forEach((pg, pIdx) => {
            const pAttrs = readAttrs(pg);
            const pFields = [];
            Array.from(pg.querySelectorAll("field")).forEach((fEl, fIdx) => {
                // Skip nested list columns inside an o2m field
                if (fEl.parentElement && fEl.parentElement.closest("field")) {
                    return;
                }
                const attrs = readAttrs(fEl);
                const hidden = isNodeHidden(attrs);
                if (hidden && !showInvisible) {
                    return;
                }
                const fname = attrs.name;
                if (!fname) {
                    return;
                }
                const meta = fieldsMap[fname] || {};
                const subList = fEl.querySelector("list, tree");
                const subCols = subList
                    ? Array.from(subList.querySelectorAll(":scope > field"))
                          .filter((c) => !isNodeHidden(readAttrs(c)))
                          .slice(0, 6)
                          .map((c) => c.getAttribute("string") || c.getAttribute("name"))
                    : [];
                pFields.push({
                    key: `pf_${pIdx}_${fIdx}_${fname}`,
                    tag: "field",
                    attrs,
                    label: attrs.string || meta.string || fname,
                    isInvisible: hidden,
                    isOne2Many: meta.type === "one2many" || Boolean(subList),
                    subColumns: subCols.length ? subCols : ["Description"],
                    xpath: `//field[@name='${fname}']`,
                });
            });
            empty.pages.push({
                key: `pg_${pIdx}_${pAttrs.name || pIdx}`,
                tag: "page",
                attrs: pAttrs,
                label: pAttrs.string || `Page ${pIdx + 1}`,
                xpath: pAttrs.name
                    ? `//page[@name='${pAttrs.name}']`
                    : `//notebook/page[${pIdx + 1}]`,
                fields: pFields,
            });
        });
    }

    return empty;
}

export class FormCanvas extends Component {
    static template = "web_studio.FormCanvas";
    static components = { StudioApprovalBadge };

    props = useProps({
        resModel: t.string(),
        arch: t.string(),
        modelFields: t.object(),
        sampleRecord: t.any().optional(),
        recordId: t.any().optional(),
        selectedNode: t.any().optional(),
        showInvisible: t.boolean().optional(),
        onSelectNode: t.function(),
        onDropAt: t.function(),
        onAddButton: t.function(),
        onAddStage: t.function(),
        onAddStatusbar: t.function(),
        onAddPicture: t.function(),
        onAddTab: t.function(),
        onAddChatter: t.function(),
    });

    setup() {
        this.state = proxy({
            activePageIdx: 0,
            dragOverKey: null,
        });
    }

    get parsed() {
        return parseFormArch(
            this.props.arch,
            this.props.modelFields || {},
            Boolean(this.props.showInvisible)
        );
    }

    get activePageIndex() {
        const len = this.parsed.pages.length;
        return this.state.activePageIdx < len ? this.state.activePageIdx : 0;
    }

    get activePage() {
        return this.parsed.pages[this.activePageIndex] || null;
    }

    get recordTitle() {
        const rec = this.props.sampleRecord;
        if (!rec) {
            return "New";
        }
        return rec.display_name || rec.name || rec.x_name || "New";
    }

    get statusbarDisplayValue() {
        const sb = this.parsed.statusbar;
        const rec = this.props.sampleRecord;
        if (!sb || !rec) {
            return "Draft";
        }
        const fname = sb.attrs.name;
        const val = rec[fname];
        const meta = (this.props.modelFields || {})[fname] || {};
        if (Array.isArray(val) && val[1]) {
            return val[1];
        }
        if (meta.selection && val) {
            const pair = meta.selection.find((s) => s[0] === val);
            if (pair) {
                return pair[1];
            }
        }
        return val ? String(val) : "Draft";
    }

    get hasSelectedFieldInGroups() {
        const sel = this.props.selectedNode && this.props.selectedNode.xpath;
        if (!sel) {
            return false;
        }
        return this.parsed.groupColumns.some((col) =>
            col.fields.some((f) => f.xpath === sel)
        );
    }

    isGroupSelected(col) {
        const sel = this.props.selectedNode && this.props.selectedNode.xpath;
        return Boolean(sel && col.fields.some((f) => f.xpath === sel));
    }

    isSelected(xpath) {
        return Boolean(this.props.selectedNode && this.props.selectedNode.xpath === xpath);
    }

    formatFieldValue(fld) {
        const rec = this.props.sampleRecord;
        if (!rec) {
            return fld.attrs.placeholder || "";
        }
        const fname = fld.attrs.name;
        const val = rec[fname];
        if (val === false || val === null || val === undefined) {
            return fld.attrs.placeholder || "";
        }
        if (Array.isArray(val)) {
            if (val.length === 2 && typeof val[1] === "string") {
                return val[1];
            }
            return `${val.length} item(s)`;
        }
        if (typeof val === "object") {
            return val.display_name || JSON.stringify(val);
        }
        const meta = (this.props.modelFields || {})[fname] || {};
        if (meta.selection) {
            const found = meta.selection.find((s) => s[0] === val);
            if (found) {
                return found[1];
            }
        }
        if (typeof val === "boolean") {
            return val ? "Yes" : "No";
        }
        return String(val);
    }

    formatO2mSummary(pf) {
        const rec = this.props.sampleRecord;
        const raw = rec && rec[pf.attrs.name];
        if (Array.isArray(raw) && raw.length) {
            return `${raw.length} line item(s)`;
        }
        return "Embedded lines table";
    }

    selectPage(idx, pg) {
        this.state.activePageIdx = idx;
        this.props.onSelectNode(pg);
    }

    setDragOver(key) {
        this.state.dragOverKey = key;
    }

    clearDragOver() {
        this.state.dragOverKey = null;
    }

    onDropOnHook(xpath, position, ev) {
        this.state.dragOverKey = null;
        this.props.onDropAt(xpath, position, ev);
    }
}
