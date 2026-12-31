// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { user } from "@web/core/user";

import { StudioApprovalBadge } from "@web_studio/approval/studio_approval";
import { dropPositionForEvent } from "@web_studio/editor/studio_helpers";

function readAttrs(el) {
    const out = {};
    for (const attr of el.attributes || []) {
        out[attr.name] = attr.value;
    }
    return out;
}

function buildEvalContext(sampleRecord, fieldsMap) {
    const ctx = {
        id: sampleRecord && sampleRecord.id ? sampleRecord.id : false,
        uid: user.userId || 2,
        context: {},
        parent: {},
    };
    for (const [fname, meta] of Object.entries(fieldsMap || {})) {
        const ftype = meta && meta.type;
        if (ftype === "integer" || ftype === "float" || ftype === "monetary") {
            ctx[fname] = 0;
        } else if (ftype === "one2many" || ftype === "many2many") {
            ctx[fname] = [];
        } else {
            ctx[fname] = false;
        }
    }
    if (sampleRecord) {
        for (const [k, v] of Object.entries(sampleRecord)) {
            if (Array.isArray(v) && v.length === 2 && typeof v[0] === "number" && typeof v[1] === "string") {
                ctx[k] = v[0];
            } else {
                ctx[k] = v;
            }
        }
    }
    return ctx;
}

function evalInvisible(expr, evalCtx) {
    if (!expr) {
        return false;
    }
    const trimmed = String(expr).trim();
    if (!trimmed || trimmed === "0" || trimmed === "False" || trimmed === "false") {
        return false;
    }
    if (trimmed === "1" || trimmed === "True" || trimmed === "true") {
        return true;
    }
    try {
        return Boolean(evaluateBooleanExpr(trimmed, evalCtx));
    } catch {
        return false;
    }
}

function isElementOrAncestorHidden(el, stopEl, evalCtx) {
    let cur = el;
    while (cur && cur !== stopEl && cur.nodeType === 1) {
        const inv = cur.getAttribute("invisible");
        if (inv && evalInvisible(inv, evalCtx)) {
            return true;
        }
        cur = cur.parentElement;
    }
    return false;
}

function friendlyColumnTitle(name) {
    const known = {
        name: "Description",
        product_id: "Product",
        product_template_id: "Product",
        product_uom_qty: "Quantity",
        quantity: "Quantity",
        product_uom_id: "UoM",
        product_uom: "UoM",
        price_unit: "Unit Price",
        discount: "Disc.%",
        tax_ids: "Taxes",
        tax_id: "Taxes",
        price_subtotal: "Amount",
        price_total: "Total",
    };
    if (known[name]) {
        return known[name];
    }
    return String(name || "")
        .replace(/^x_studio_/, "")
        .replace(/_id$/, "")
        .replace(/_ids$/, "")
        .replace(/_/g, " ")
        .replace(/\b\w/g, (c) => c.toUpperCase());
}

function extractSubListColumns(subList, evalCtx, showInvisible) {
    if (!subList) {
        return [];
    }
    const parentCtx = { ...evalCtx, parent: evalCtx };
    const cols = [];
    const seen = new Set();
    const numericNames = new Set([
        "product_uom_qty",
        "quantity",
        "qty_delivered",
        "qty_invoiced",
        "price_unit",
        "discount",
        "price_subtotal",
        "price_total",
    ]);
    const monetaryNames = new Set(["price_subtotal", "price_total"]);

    const pushCol = (fname, label, widget, subFields = null) => {
        if (!fname || seen.has(fname)) {
            return;
        }
        seen.add(fname);
        const isMonetary = monetaryNames.has(fname) || widget === "monetary";
        const isNumeric = isMonetary || numericNames.has(fname);
        cols.push({
            name: fname,
            label: label || friendlyColumnTitle(fname),
            isMonetary,
            isNumeric,
            isTags: widget === "many2many_tax_tags" || widget === "many2many_tags" || fname === "tax_ids",
            subFields: subFields && subFields.length ? subFields : [{ name: fname, invisible: "", decorationIt: "" }],
        });
    };

    for (const child of Array.from(subList.children)) {
        const tag = child.tagName && child.tagName.toLowerCase();
        if (tag === "field") {
            const ca = readAttrs(child);
            if (!ca.name || ca.widget === "handle") {
                continue;
            }
            if (!showInvisible) {
                if (ca.optional === "hide") {
                    continue;
                }
                if (evalInvisible(ca.column_invisible, parentCtx)) {
                    continue;
                }
            }
            pushCol(ca.name, ca.string, ca.widget);
        } else if (tag === "column") {
            const colAttrs = readAttrs(child);
            if (!showInvisible && evalInvisible(colAttrs.column_invisible, parentCtx)) {
                continue;
            }
            const fieldEls = Array.from(child.querySelectorAll(":scope > field"));
            const visibleSub = [];
            const seenSub = new Set();
            let primaryAttrs = null;
            for (const f of fieldEls) {
                const fa = readAttrs(f);
                if (!fa.name || fa.widget === "handle") {
                    continue;
                }
                if (!showInvisible) {
                    if (fa.optional === "hide") {
                        continue;
                    }
                    if (evalInvisible(fa.column_invisible, parentCtx)) {
                        continue;
                    }
                }
                if (!primaryAttrs) {
                    primaryAttrs = fa;
                }
                if (!seenSub.has(fa.name)) {
                    seenSub.add(fa.name);
                    visibleSub.push({
                        name: fa.name,
                        invisible: fa.invisible || "",
                        decorationIt: fa["decoration-it"] || "",
                    });
                }
            }
            if (primaryAttrs && visibleSub.length) {
                // Render primary product label before secondary description when both share a column
                const hasLabel = visibleSub.some((s) => s.name === "label");
                const hasName = visibleSub.some((s) => s.name === "name");
                if (hasLabel && hasName) {
                    visibleSub.sort((a, b) => {
                        if (a.name === "label") return -1;
                        if (b.name === "label") return 1;
                        return 0;
                    });
                }
                pushCol(
                    primaryAttrs.name,
                    colAttrs.string || primaryAttrs.string,
                    primaryAttrs.widget,
                    visibleSub
                );
            }
        }
        if (cols.length >= 7) {
            break;
        }
    }
    return cols;
}

function extractStatButtonDisplay(btn, fieldsMap, sampleRecord) {
    const statInfo = btn.querySelector("field[widget='statinfo'], field");
    const statTextEl = btn.querySelector(".o_stat_text");
    const attrs = readAttrs(btn);
    let label =
        attrs.string ||
        (statTextEl && statTextEl.textContent.trim()) ||
        (statInfo && statInfo.getAttribute("string")) ||
        "";
    let countVal = null;
    if (statInfo) {
        const fname = statInfo.getAttribute("name");
        const meta = (fname && fieldsMap[fname]) || {};
        if (!label) {
            label = meta.string || friendlyColumnTitle(fname);
        }
        if (sampleRecord && fname && sampleRecord[fname] !== undefined && sampleRecord[fname] !== false) {
            countVal = sampleRecord[fname];
        }
    }
    if (!label) {
        label = friendlyColumnTitle(attrs.name || "Stat");
    }
    const rawIcon = attrs.icon || "";
    const oiIcon = rawIcon && !rawIcon.startsWith("fa-") ? rawIcon : "";
    return { label, countVal, oiIcon };
}

function parseFormArch(archXml, fieldsMap, showInvisible, sampleRecord) {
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
    const sheet = root.querySelector("sheet") || root;
    const evalCtx = buildEvalContext(sampleRecord, fieldsMap);

    empty.hasChatter = Boolean(root.querySelector("chatter, .oe_chatter"));
    // Check ONLY top-level avatar fields on the sheet (never image fields nested in notebook tabs)
    empty.hasAvatar = Boolean(
        sheet.querySelector(
            ":scope > field.oe_avatar, :scope > field[widget='image'], :scope > div.oe_title field[widget='image']"
        )
    );

    // Header buttons & statusbar
    const header = root.querySelector("header");
    if (header) {
        Array.from(header.querySelectorAll("button")).forEach((btn, idx) => {
            const attrs = readAttrs(btn);
            const hidden = isElementOrAncestorHidden(btn, header, evalCtx);
            if (hidden && !showInvisible) {
                return;
            }
            const name = attrs.name || `btn_${idx}`;
            const label = attrs.string || friendlyColumnTitle(name);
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

    // Stat buttons (filter hidden stat buttons via evaluateBooleanExpr)
    const bbox = root.querySelector("div.oe_button_box, div[name='button_box']");
    if (bbox) {
        Array.from(bbox.querySelectorAll("button")).forEach((btn, idx) => {
            const attrs = readAttrs(btn);
            const hidden = isElementOrAncestorHidden(btn, bbox, evalCtx);
            if (hidden && !showInvisible) {
                return;
            }
            const info = extractStatButtonDisplay(btn, fieldsMap, sampleRecord);
            empty.statButtons.push({
                key: `stat_${idx}`,
                tag: "button",
                attrs,
                label: info.label,
                countVal: info.countVal,
                oiIcon: info.oiIcon,
                isInvisible: hidden,
                xpath: attrs.name
                    ? `//div[@name='button_box']//button[@name='${attrs.name}']`
                    : `//div[@name='button_box']//button[${idx + 1}]`,
            });
        });
    }

    // Selectable title field inside .oe_title / h1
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
                if (fEl.parentElement && fEl.parentElement.closest("field")) {
                    return;
                }
                const attrs = readAttrs(fEl);
                const hidden = isElementOrAncestorHidden(fEl, grp, evalCtx);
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
                    label: attrs.string || meta.string || friendlyColumnTitle(fname),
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
        const flat = [];
        Array.from(sheet.querySelectorAll("field")).forEach((fEl, fIdx) => {
            if (notebookFields.has(fEl) || headerFields.has(fEl) || bboxFields.has(fEl)) {
                return;
            }
            if (fEl === titleEl || (fEl.parentElement && fEl.parentElement.closest("field"))) {
                return;
            }
            const attrs = readAttrs(fEl);
            const hidden = isElementOrAncestorHidden(fEl, sheet, evalCtx);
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
                label: attrs.string || meta.string || friendlyColumnTitle(fname),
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
            if (evalInvisible(pAttrs.invisible, evalCtx) && !showInvisible) {
                return;
            }
            const pFields = [];
            Array.from(pg.querySelectorAll("field")).forEach((fEl, fIdx) => {
                if (fEl.parentElement && fEl.parentElement.closest("field")) {
                    return;
                }
                const attrs = readAttrs(fEl);
                const hidden = isElementOrAncestorHidden(fEl, pg, evalCtx);
                if (hidden && !showInvisible) {
                    return;
                }
                const fname = attrs.name;
                if (!fname) {
                    return;
                }
                const meta = fieldsMap[fname] || {};
                const subList = fEl.querySelector("list, tree");
                const subCols = extractSubListColumns(subList, evalCtx, showInvisible);
                const isTaxTotals =
                    attrs.widget === "account-tax-totals-field" ||
                    fname === "tax_totals" ||
                    meta.type === "json";
                pFields.push({
                    key: `pf_${pIdx}_${fIdx}_${fname}`,
                    tag: "field",
                    attrs,
                    label: attrs.string || meta.string || friendlyColumnTitle(fname),
                    isInvisible: hidden,
                    isOne2Many: meta.type === "one2many" || Boolean(subList),
                    isTaxTotals,
                    subColumns: subCols.length
                        ? subCols
                        : [{ name: "display_name", label: "Description" }],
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
        o2mSampleRows: t.object().optional(),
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
            dragOverPos: "after",
        });
    }

    get parsed() {
        return parseFormArch(
            this.props.arch,
            this.props.modelFields || {},
            Boolean(this.props.showInvisible),
            this.props.sampleRecord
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

    getO2mRows(pf) {
        const map = this.props.o2mSampleRows || {};
        const rows = map[pf.attrs.name];
        return Array.isArray(rows) ? rows : [];
    }

    formatO2mCell(row, col) {
        const resolved = row[`__studio_names_${col.name}`];
        if (Array.isArray(resolved) && resolved.length) {
            return resolved.join(", ");
        }
        const val = row[col.name];
        if (val === false || val === null || val === undefined) {
            return "";
        }
        if (Array.isArray(val)) {
            if (val.length === 2 && typeof val[1] === "string") {
                return val[1];
            }
            return val.length ? `${val.length} item(s)` : "";
        }
        if (typeof val === "number") {
            const numStr = val.toLocaleString(undefined, {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
            });
            return col.isMonetary ? `$ ${numStr}` : numStr;
        }
        return String(val);
    }

    getO2mCellTags(row, col) {
        const resolved = row[`__studio_names_${col.name}`];
        if (Array.isArray(resolved) && resolved.length) {
            return resolved;
        }
        return [];
    }

    getO2mCellLines(row, col) {
        const subFields =
            col.subFields && col.subFields.length ? col.subFields : [{ name: col.name }];
        if (subFields.length <= 1) {
            const txt = this.formatO2mCell(row, col);
            return txt ? [{ text: txt, italic: false }] : [];
        }
        const rowCtx = buildEvalContext(row, {});
        const hasLabel = subFields.some((s) => s.name === "label");
        const hasName = subFields.some((s) => s.name === "name");
        const nameTrimmed = hasName
            ? (this.formatO2mCell(row, { ...col, name: "name" }) || "").trim()
            : "";
        const lines = [];
        const seenTexts = new Set();
        for (const sf of subFields) {
            if (sf.invisible && evalInvisible(sf.invisible, rowCtx)) {
                continue;
            }
            let txt = (this.formatO2mCell(row, { ...col, name: sf.name }) || "").trim();
            if (sf.name === "label" && hasLabel && nameTrimmed && txt.endsWith(nameTrimmed)) {
                const stripped = txt.slice(0, txt.length - nameTrimmed.length).trim();
                if (stripped) {
                    txt = stripped;
                }
            }
            if (!txt || seenTexts.has(txt)) {
                continue;
            }
            seenTexts.add(txt);
            const italic = Boolean(sf.decorationIt && evalInvisible(sf.decorationIt, rowCtx));
            lines.push({ text: txt, italic });
        }
        return lines;
    }

    formatTaxTotals(pf) {
        const rec = this.props.sampleRecord;
        const raw = rec && rec[pf.attrs.name];
        let parsed = raw;
        if (typeof raw === "string") {
            try {
                parsed = JSON.parse(raw);
            } catch {
                parsed = null;
            }
        }
        if (!parsed || typeof parsed !== "object") {
            return [];
        }
        const rows = [];
        const fmt = (n) =>
            typeof n === "number"
                ? `$ ${n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                : String(n ?? "");
        for (const sub of parsed.subtotals || []) {
            rows.push({
                key: `sub_${sub.name || rows.length}`,
                label: `${sub.name || "Untaxed Amount"}:`,
                value: fmt(sub.base_amount_currency ?? sub.base_amount),
                bold: false,
            });
            for (const tg of sub.tax_groups || []) {
                rows.push({
                    key: `tg_${tg.id || rows.length}`,
                    label: `${tg.group_name || "Tax"}:`,
                    value: fmt(tg.tax_amount_currency ?? tg.tax_amount),
                    bold: false,
                });
            }
        }
        if (parsed.total_amount_currency !== undefined || parsed.total_amount !== undefined) {
            rows.push({
                key: "total",
                label: "Total:",
                value: fmt(parsed.total_amount_currency ?? parsed.total_amount),
                bold: true,
            });
        }
        return rows;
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
            return val.display_name || "";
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
        return "No lines yet";
    }

    selectPage(idx, pg) {
        this.state.activePageIdx = idx;
        this.props.onSelectNode(pg);
    }

    setDragOver(key) {
        this.state.dragOverKey = key;
        this.state.dragOverPos = "after";
    }

    /** Item 10: a row/column itself accepts a drop before or after (larger hit area). */
    setRowDragOver(key, ev) {
        const pos = dropPositionForEvent(ev, ev.currentTarget, "y");
        this.state.dragOverKey = `${key}_${pos}`;
        this.state.dragOverPos = pos;
    }

    /** Item 7: drag an existing field/column to move it. */
    onFieldDragStart(node, ev) {
        if (!node || !node.xpath) {
            return;
        }
        const payload = {
            kind: "move",
            node: { tag: node.tag || "field", attrs: node.attrs || {}, xpath: node.xpath },
        };
        if (ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            ev.dataTransfer.setData("application/x-studio-drag", JSON.stringify(payload));
        }
    }

    onDropOnRow(xpath, ev) {
        const pos = dropPositionForEvent(ev, ev.currentTarget, "y");
        this.clearDragOver();
        this.props.onDropAt(xpath, pos, ev);
    }

    clearDragOver() {
        this.state.dragOverKey = null;
    }

    onDropOnHook(xpath, position, ev) {
        this.state.dragOverKey = null;
        this.props.onDropAt(xpath, position, ev);
    }
}
