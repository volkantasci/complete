// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { visitXML } from "@web/core/utils/xml";

const DEFAULT_RANGES = [
    { name: "day", string: "Day", span: "day", step: "day", hotkey: "e", default: false },
    { name: "week", string: "Week", span: "week", step: "day", hotkey: "w", default: true },
    { name: "month", string: "Month", span: "month", step: "day", hotkey: "m", default: false },
];

function parseBoolAttr(raw, fallback) {
    if (raw === undefined || raw === null || raw === "") {
        return fallback;
    }
    const lower = String(raw).trim().toLowerCase();
    return lower === "1" || lower === "true" || lower === "yes";
}

export class GridArchParser {
    parse(xmlDoc, models, modelName) {
        const fields = (models && models[modelName] && models[modelName].fields) || {};
        const info = {
            title: xmlDoc.getAttribute("string") || "",
            editable: parseBoolAttr(xmlDoc.getAttribute("editable"), false),
            create: parseBoolAttr(xmlDoc.getAttribute("create"), true),
            edit: parseBoolAttr(xmlDoc.getAttribute("edit"), true),
            delete: parseBoolAttr(xmlDoc.getAttribute("delete"), true),
            createInline: parseBoolAttr(xmlDoc.getAttribute("create_inline"), false),
            displayEmpty: parseBoolAttr(xmlDoc.getAttribute("display_empty"), false),
            barchartTotal: parseBoolAttr(xmlDoc.getAttribute("barchart_total"), false),
            hideLineTotal: parseBoolAttr(xmlDoc.getAttribute("hide_line_total"), false),
            hideColumnTotal: parseBoolAttr(xmlDoc.getAttribute("hide_column_total"), false),
            formViewId: xmlDoc.getAttribute("form_view_id")
                ? parseInt(xmlDoc.getAttribute("form_view_id"), 10) || false
                : false,
            openAction: xmlDoc.getAttribute("action") || null,
            openActionType: xmlDoc.getAttribute("type") || "object",
            sample: parseBoolAttr(xmlDoc.getAttribute("sample"), false),
            jsClass: xmlDoc.getAttribute("js_class") || null,
            className: xmlDoc.getAttribute("class") || "",
            sectionField: null,
            rowFields: [],
            colField: null,
            measureField: null,
            measureString: "",
            measureOperator: "sum",
            measureWidget: null,
            measureReadonly: false,
            readonlyField: null,
            readonlyOperator: "bool_and",
            ranges: [],
            defaultRange: null,
            buttons: [],
        };

        visitXML(xmlDoc, (node) => {
            if (node.tagName === "button") {
                info.buttons.push({
                    name: node.getAttribute("name") || "",
                    string: node.getAttribute("string") || "",
                    type: node.getAttribute("type") || "object",
                    className: node.getAttribute("class") || "btn-primary",
                    hotkey: node.getAttribute("data-hotkey") || node.getAttribute("hotkey") || "",
                    invisible: node.getAttribute("invisible") || "",
                    groups: node.getAttribute("groups") || "",
                });
                return false;
            }
            if (node.tagName !== "field") {
                return;
            }
            const name = node.getAttribute("name");
            if (!name) {
                return false;
            }
            const ftype = node.getAttribute("type") || "row";
            const widget = node.getAttribute("widget") || null;
            const invisible = parseBoolAttr(node.getAttribute("invisible"), false);
            const fieldMeta = fields[name] || {};

            if (ftype === "row") {
                const isSection = parseBoolAttr(node.getAttribute("section"), false);
                const spec = {
                    name,
                    string: node.getAttribute("string") || fieldMeta.string || name,
                    widget,
                    invisible,
                    section: isSection,
                    type: fieldMeta.type || "char",
                    relation: fieldMeta.relation || null,
                };
                if (isSection && !info.sectionField) {
                    info.sectionField = spec;
                } else {
                    info.rowFields.push(spec);
                }
            } else if (ftype === "col") {
                info.colField = {
                    name,
                    string: node.getAttribute("string") || fieldMeta.string || name,
                    type: fieldMeta.type || "date",
                };
                for (const child of node.children || []) {
                    if (child.tagName === "range") {
                        const span = child.getAttribute("span") || "week";
                        const step = child.getAttribute("step") || (span === "year" ? "month" : "day");
                        const rng = {
                            name: child.getAttribute("name") || span,
                            string: child.getAttribute("string") || span,
                            span,
                            step,
                            hotkey: child.getAttribute("hotkey") || "",
                            default: parseBoolAttr(child.getAttribute("default"), false),
                        };
                        info.ranges.push(rng);
                        if (rng.default) {
                            info.defaultRange = rng.name;
                        }
                    }
                }
            } else if (ftype === "measure") {
                info.measureField = name;
                info.measureString =
                    node.getAttribute("string") ||
                    fieldMeta.string ||
                    (name === "__count" ? _t("Total") : name);
                info.measureOperator = node.getAttribute("operator") || "sum";
                info.measureWidget = widget || (fieldMeta.type === "integer" ? "integer" : "float");
                info.measureReadonly = parseBoolAttr(node.getAttribute("readonly"), false);
            } else if (ftype === "readonly") {
                info.readonlyField = name;
                info.readonlyOperator = node.getAttribute("operator") || "bool_and";
            }
            return false;
        });

        if (!info.ranges.length) {
            info.ranges = DEFAULT_RANGES.map((r) => ({ ...r }));
        }
        if (!info.defaultRange) {
            const def = info.ranges.find((r) => r.default) || info.ranges[0];
            info.defaultRange = def.name;
        }
        if (!info.measureField) {
            info.measureField = "__count";
            info.measureString = _t("Total");
            info.measureWidget = "integer";
        }
        return info;
    }
}
