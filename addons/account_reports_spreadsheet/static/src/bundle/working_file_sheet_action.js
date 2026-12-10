// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { AbstractSpreadsheetAction } from "@spreadsheet_edition/bundle/actions/abstract_spreadsheet_action";

export class WorkingFileSpreadsheetAction extends AbstractSpreadsheetAction {
    static path = "working-file-sheet";

    resModel = "account.working.file.sheet";
    breadcrumbLabel = _t("Working Files");
}

registry
    .category("actions")
    .add("action_open_working_file_sheet", WorkingFileSpreadsheetAction, { force: true });
