// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";

const KNOWLEDGE_PUBLIC_PREFIXES = ["/knowledge/article/", "/knowledge/home"];

registry.category("isTopWindowURL").add("website_knowledge", ({ pathname }) => {
    const path = pathname || "";
    return KNOWLEDGE_PUBLIC_PREFIXES.some((prefix) => path === prefix || path.startsWith(prefix));
});
