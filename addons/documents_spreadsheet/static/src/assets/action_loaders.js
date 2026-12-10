// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { addSpreadsheetActionLazyLoader } from "@spreadsheet/assets_backend/spreadsheet_action_loader";

const actionsRegistry = registry.category("actions");

addSpreadsheetActionLazyLoader("action_open_spreadsheet", "spreadsheet", _t("Spreadsheet"));
const sheetEntry = actionsRegistry.get("action_open_spreadsheet");
if (sheetEntry) {
    sheetEntry.target = "fullscreen";
}

addSpreadsheetActionLazyLoader(
    "action_open_template",
    "spreadsheet-template",
    _t("Spreadsheet Template")
);
const templateEntry = actionsRegistry.get("action_open_template");
if (templateEntry) {
    templateEntry.target = "fullscreen";
}
