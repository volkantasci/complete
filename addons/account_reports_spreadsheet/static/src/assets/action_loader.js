// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { addSpreadsheetActionLazyLoader } from "@spreadsheet/assets_backend/spreadsheet_action_loader";

addSpreadsheetActionLazyLoader(
    "action_open_working_file_sheet",
    "working-file-sheet",
    _t("Working File Spreadsheet")
);
const wfSheetLoader = registry.category("actions").get("action_open_working_file_sheet");
if (wfSheetLoader) {
    wfSheetLoader.target = "fullscreen";
}
