// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { router } from "@web/core/browser/router";
import { patch } from "@web/core/utils/patch";

const NUMERIC_SHEET_SEGMENT = /\/spreadsheet\/(\d+)(\/|$)/;

patch(router, {
    stateToUrl(state) {
        const built = super.stateToUrl(state);
        if (!state || !state.access_token || !NUMERIC_SHEET_SEGMENT.test(built)) {
            return built;
        }
        try {
            const parsed = new URL(built, window.location.origin);
            const token = parsed.searchParams.get("access_token") || state.access_token;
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
