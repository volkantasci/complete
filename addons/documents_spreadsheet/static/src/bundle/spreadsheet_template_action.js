// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { AbstractSpreadsheetAction } from "@spreadsheet_edition/bundle/actions/abstract_spreadsheet_action";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

export class SpreadsheetTemplateAction extends AbstractSpreadsheetAction {
    static path = "spreadsheet-template";
    static displayName = _t("Spreadsheet Template");
    resModel = "spreadsheet.template";
    threadField = "template_id";
    breadcrumbLabel = _t("Templates");

    get supportsNewSpreadsheet() {
        return true;
    }
}

registry
    .category("actions")
    .add("action_open_template", SpreadsheetTemplateAction, { force: true });
