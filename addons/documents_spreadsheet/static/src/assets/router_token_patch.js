// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { router } from "@web/core/browser/router";
import { patch } from "@web/core/utils/patch";

const NUMERIC_SHEET_SEGMENT = /\/spreadsheet\/(\d+)(\/|\?|#|$)/;

patch(router, {
    stateToUrl(state) {
        const built = super.stateToUrl(state);
        const stack = state && Array.isArray(state.actionStack) ? state.actionStack : [];
        const tail = stack.length ? stack[stack.length - 1] : null;
        const stateToken = (state && state.access_token) || (tail && tail.access_token);
        if (!stateToken || !NUMERIC_SHEET_SEGMENT.test(built)) {
            return built;
        }
        try {
            const parsed = new URL(built, window.location.origin);
            const token = parsed.searchParams.get("access_token") || stateToken;
            if (token && String(token).length >= 24) {
                parsed.pathname = parsed.pathname.replace(
                    NUMERIC_SHEET_SEGMENT,
                    `/spreadsheet/${encodeURIComponent(token)}$2`
                );
                parsed.searchParams.delete("access_token");
                return `${parsed.pathname}${parsed.search}${parsed.hash}`;
            }
        } catch {
            // Preserve base URL output when serialization receives a relative fragment
        }
        return built;
    },
});
