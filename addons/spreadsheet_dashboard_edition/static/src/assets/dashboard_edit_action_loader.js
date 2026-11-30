// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { addSpreadsheetActionLazyLoader } from "@spreadsheet/assets_backend/spreadsheet_action_loader";

addSpreadsheetActionLazyLoader("action_edit_dashboard", "dashboard-edit", _t("Dashboard"));
const dashboardEditLoader = registry.category("actions").get("action_edit_dashboard");
if (dashboardEditLoader) {
    dashboardEditLoader.target = "fullscreen";
}
