// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { deserializeDate } from "@web/core/l10n/dates";
import { patch } from "@web/core/utils/patch";
import {
    AbstractSpreadsheetAction as BaseSpreadsheetEditorAction,
} from "@spreadsheet_edition/bundle/actions/abstract_spreadsheet_action";

function parseIsoFiscalBound(rawDate) {
    if (!rawDate || typeof rawDate !== "string") {
        return undefined;
    }
    try {
        return deserializeDate(rawDate);
    } catch {
        return undefined;
    }
}

patch(BaseSpreadsheetEditorAction.prototype, {
    getModelConfig(serverData) {
        const modelConfig = super.getModelConfig(...arguments);
        const startBound = parseIsoFiscalBound(serverData && serverData.current_fiscal_year_start);
        const endBound = parseIsoFiscalBound(serverData && serverData.current_fiscal_year_end);
        if (startBound && endBound && modelConfig.custom) {
            modelConfig.custom.currentFiscalYearStart = startBound;
            modelConfig.custom.currentFiscalYearEnd = endBound;
        }
        return modelConfig;
    },
});
