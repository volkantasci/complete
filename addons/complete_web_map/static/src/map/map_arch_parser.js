// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { visitXML } from "@web/core/utils/xml";

export function parseCompleteMapArch(arch, fields) {
    const info = {
        title: arch.getAttribute("panel_title") || arch.getAttribute("string") || "Map",
        partnerField: arch.getAttribute("res_partner") || null,
        defaultOrder: arch.getAttribute("default_order") || null,
        routing: ["1", "true", "True"].includes(arch.getAttribute("routing") || ""),
        hideName: ["1", "true", "True"].includes(arch.getAttribute("hide_name") || ""),
        hideAddress: ["1", "true", "True"].includes(arch.getAttribute("hide_address") || ""),
        limit: parseInt(arch.getAttribute("limit") || "80", 10) || 80,
        displayFields: [],
    };

    visitXML(arch, (node) => {
        if (node.tagName === "field") {
            const name = node.getAttribute("name");
            if (name && fields[name] && !info.displayFields.includes(name)) {
                info.displayFields.push(name);
            }
        }
    });
    return info;
}
