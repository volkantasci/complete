// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";

const TECHNICAL_KANBAN_FIELDS = new Set([
    "id",
    "avatar_128",
    "image_128",
    "image_1920",
    "activity_state",
    "activity_ids",
    "activity_type_icon",
    "color",
    "type",
    "is_company",
    "parent_id",
    "active",
    "company_type",
    "commercial_partner_id",
]);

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
        resModel: t.string().optional(),
        arch: t.string(),
        modelFields: t.object(),
        sampleRecord: t.any().optional(),
        m2mTagNames: t.object().optional(),
        selectedNode: t.any().optional(),
        onSelectNode: t.function(),
        onDropAt: t.function(),
        onAddButton: t.function(),
    });

    setup() {
        this.state = proxy({ dragOver: false });
    }

    get avatarUrl() {
        const rec = this.props.sampleRecord;
        const fields = this.props.modelFields || {};
        if (!rec || !rec.id || !this.props.resModel) {
            return null;
        }
        if (fields.avatar_128) {
            return `/web/image/${this.props.resModel}/${rec.id}/avatar_128`;
        }
        if (fields.image_128) {
            return `/web/image/${this.props.resModel}/${rec.id}/image_128`;
        }
        return null;
    }

    get parsed() {
        const out = { hasAside: false, cardFields: [], tagFields: [], footerCounters: [] };
        if (!this.props.arch) {
            return out;
        }
        const doc = new DOMParser().parseFromString(this.props.arch, "application/xml");
        if (doc.querySelector("parsererror")) {
            return out;
        }
        const card =
            doc.querySelector("t[t-name='card'], t[t-name='kanban-box']") || doc.documentElement;
        const aside = card.querySelector("aside");
        const footer = card.querySelector("footer");
        out.hasAside = Boolean(aside);
        const asideFields = new Set(aside ? Array.from(aside.querySelectorAll("field")) : []);
        const footerFields = new Set(footer ? Array.from(footer.querySelectorAll("field")) : []);
        const rec = this.props.sampleRecord;
        const seen = new Set();

        Array.from(card.querySelectorAll("field")).forEach((fEl, idx) => {
            if (asideFields.has(fEl)) {
                return;
            }
            const attrs = readAttrs(fEl);
            const fname = attrs.name;
            if (!fname || seen.has(fname)) {
                return;
            }
            if (attrs.invisible === "1" || attrs.invisible === "True") {
                return;
            }
            const meta = (this.props.modelFields || {})[fname] || {};
            if (
                TECHNICAL_KANBAN_FIELDS.has(fname) ||
                meta.type === "binary" ||
                meta.type === "properties"
            ) {
                return;
            }
            seen.add(fname);
            const node = {
                key: `kf_${idx}_${fname}`,
                tag: "field",
                attrs,
                meta,
                label: attrs.string || meta.string || fname,
                xpath: `//templates//field[@name='${fname}']`,
            };

            if (attrs.widget === "many2many_tags" || fname.includes("category_id") || fname.includes("tag_ids")) {
                out.tagFields.push(node);
                return;
            }
            if (footerFields.has(fEl) || meta.type === "integer" || meta.type === "one2many" || meta.type === "many2many") {
                const rawVal = rec && rec[fname];
                const num = Array.isArray(rawVal) ? rawVal.length : Number(rawVal || 0);
                if (num > 0) {
                    out.footerCounters.push({ ...node, count: num });
                }
                return;
            }
            // Hide empty secondary fields (and empty relational arrays) on the sample card
            if (rec && idx > 0) {
                const val = rec[fname];
                if (
                    val === false ||
                    val === null ||
                    val === undefined ||
                    val === "" ||
                    (Array.isArray(val) && val.length === 0)
                ) {
                    return;
                }
            }
            out.cardFields.push(node);
        });

        // Ensure at least display_name / first title field is present
        if (!out.cardFields.length && rec && rec.display_name) {
            out.cardFields.push({
                key: "kf_title",
                tag: "field",
                attrs: { name: "display_name" },
                meta: (this.props.modelFields || {}).display_name || {},
                label: "Name",
                xpath: "//templates//field[@name='display_name']",
            });
        }
        return out;
    }

    isSelected(xpath) {
        return Boolean(this.props.selectedNode && this.props.selectedNode.xpath === xpath);
    }

    getTagsForField(tf) {
        const tagMap = this.props.m2mTagNames || {};
        const names = tagMap[tf.attrs.name];
        if (Array.isArray(names) && names.length) {
            return names;
        }
        const rec = this.props.sampleRecord;
        const raw = rec && rec[tf.attrs.name];
        if (Array.isArray(raw) && raw.length) {
            return [`${raw.length} tag(s)`];
        }
        return [];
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
            if (val.length === 0) {
                return "";
            }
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
