// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { visitXML } from "@web/core/utils/xml";

const DEFAULT_RANGES = [
    { name: "week", string: "Week", span: "week" },
    { name: "month", string: "Month", span: "month" },
    { name: "year", string: "Year", span: "year" },
];

export function parseCompleteGridArch(arch, fields) {
    const info = {
        title: arch.getAttribute("string") || "",
        editable: ["1", "true", "True"].includes(arch.getAttribute("editable") || ""),
        displayEmpty: ["1", "true", "True"].includes(arch.getAttribute("display_empty") || ""),
        hideLineTotal: ["1", "true", "True"].includes(arch.getAttribute("hide_line_total") || ""),
        hideColumnTotal: ["1", "true", "True"].includes(
            arch.getAttribute("hide_column_total") || ""
        ),
        defaultSpan: arch.getAttribute("default_span") || "week",
        rowFields: [],
        colField: null,
        measureField: null,
        ranges: [],
    };

    visitXML(arch, (node) => {
        if (node.tagName === "field") {
            const name = node.getAttribute("name");
            const type = node.getAttribute("type") || "row";
            if (!name || !fields[name]) {
                return;
            }
            if (type === "col") {
                info.colField = name;
            } else if (type === "measure") {
                info.measureField = name;
            } else {
                info.rowFields.push(name);
            }
        } else if (node.tagName === "range") {
            const span = node.getAttribute("span") || node.getAttribute("name") || "week";
            info.ranges.push({
                name: node.getAttribute("name") || span,
                string: node.getAttribute("string") || span,
                span,
            });
            if (["1", "true", "True"].includes(node.getAttribute("default") || "")) {
                info.defaultSpan = span;
            }
        }
    });

    if (!info.ranges.length) {
        info.ranges = DEFAULT_RANGES;
    }
    return info;
}
