// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { addSpreadsheetActionLazyLoader } from "@spreadsheet/assets_backend/spreadsheet_action_loader";

const SHEET_TAG = "action_open_working_file_sheet";
const SHEET_ROUTE = "working-file-sheet";

addSpreadsheetActionLazyLoader(SHEET_TAG, SHEET_ROUTE, _t("Working File Spreadsheet"));
const wfSheetLoader = registry.category("actions").get(SHEET_TAG);
if (wfSheetLoader) {
    wfSheetLoader.target = "fullscreen";
}
