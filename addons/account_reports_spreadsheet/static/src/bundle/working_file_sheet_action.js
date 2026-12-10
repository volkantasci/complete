// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { AbstractSpreadsheetAction as BaseWorkbookAction } from "@spreadsheet_edition/bundle/actions/abstract_spreadsheet_action";

const TARGET_MODEL = "account.working.file.sheet";

export class WorkingFileSpreadsheetAction extends BaseWorkbookAction {
    static path = "working-file-sheet";

    setup() {
        this.resModel = TARGET_MODEL;
        this.breadcrumbLabel = _t("Working Files");
        super.setup();
    }
}

registry
    .category("actions")
    .add("action_open_working_file_sheet", WorkingFileSpreadsheetAction, { force: true });
