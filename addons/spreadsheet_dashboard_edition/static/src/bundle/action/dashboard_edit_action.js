// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    AbstractSpreadsheetAction as BaseSpreadsheetEditor,
} from "@spreadsheet_edition/bundle/actions/abstract_spreadsheet_action";

const DASHBOARD_MODEL = "spreadsheet.dashboard";

export class DashboardSpreadsheetEditor extends BaseSpreadsheetEditor {
    static path = "dashboard-edit";

    resModel = DASHBOARD_MODEL;
    breadcrumbLabel = _t("Dashboards");

    setup() {
        super.setup();
        this.loaderSvc = useService("spreadsheet_dashboard_loader");
    }

    get supportsShare() {
        return true;
    }

    onBreadcrumbBack() {
        if (this.loaderSvc) {
            this.loaderSvc.clear();
        }
        this.actionService.doAction({
            type: "ir.actions.client",
            tag: "action_spreadsheet_dashboard",
            params: { dashboard_id: this.spreadsheetId },
        });
    }

    async togglePublished() {
        if (this.state.isReadonly || !this.spreadsheetId) {
            return;
        }
        const previous = this.state.isPublished;
        const target = !previous;
        this.state.isPublished = target;
        try {
            await this.orm.write(DASHBOARD_MODEL, [this.spreadsheetId], { is_published: target });
        } catch (err) {
            this.state.isPublished = previous;
            throw err;
        }
    }

    async shareSpreadsheet(frozenData, xlsxPayload) {
        return this.orm.call("spreadsheet.dashboard.share", "action_get_share_url", [
            {
                dashboard_id: this.spreadsheetId,
                spreadsheet_data: JSON.stringify(frozenData),
                excel_files: xlsxPayload.files,
            },
        ]);
    }
}

registry.category("actions").add("action_edit_dashboard", DashboardSpreadsheetEditor, {
    force: true,
});
