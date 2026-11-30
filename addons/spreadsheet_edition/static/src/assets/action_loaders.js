// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { addSpreadsheetActionLazyLoader } from "@spreadsheet/assets_backend/spreadsheet_action_loader";

addSpreadsheetActionLazyLoader(
    "action_open_spreadsheet_history",
    "spreadsheet-history",
    _t("Version History")
);
const historyLoader = registry.category("actions").get("action_open_spreadsheet_history");
if (historyLoader) {
    historyLoader.target = "fullscreen";
}
