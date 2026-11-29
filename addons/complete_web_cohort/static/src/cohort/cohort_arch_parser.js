// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { visitXML } from "@web/core/utils/xml";

const NUMERIC_TYPES = new Set(["integer", "float", "monetary"]);

export function parseCompleteCohortArch(arch, fields) {
    const info = {
        title: arch.getAttribute("string") || "Cohort",
        dateStart: arch.getAttribute("date_start"),
        dateStop: arch.getAttribute("date_stop"),
        interval: arch.getAttribute("interval") || "month",
        mode: arch.getAttribute("mode") || "retention",
        timeline: arch.getAttribute("timeline") || "forward",
        measure: arch.getAttribute("measure") || "__count",
        disableLinking: ["1", "true", "True"].includes(
            arch.getAttribute("disable_linking") || ""
        ),
        measures: [{ name: "__count", string: "Count" }],
    };

    const seen = new Set(["__count"]);
    visitXML(arch, (node) => {
        if (node.tagName === "field") {
            const name = node.getAttribute("name");
            const f = fields[name];
            if (f && NUMERIC_TYPES.has(f.type) && !seen.has(name)) {
                seen.add(name);
                info.measures.push({ name, string: node.getAttribute("string") || f.string });
            }
            if (node.getAttribute("type") === "measure" && f) {
                info.measure = name;
            }
        }
    });

    for (const [name, f] of Object.entries(fields)) {
        if (NUMERIC_TYPES.has(f.type) && f.store && name !== "id" && !seen.has(name)) {
            seen.add(name);
            info.measures.push({ name, string: f.string });
        }
    }
    return info;
}
