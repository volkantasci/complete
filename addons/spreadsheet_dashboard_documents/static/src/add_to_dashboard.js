// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { SpreadsheetAction } from "@documents_spreadsheet/bundle/spreadsheet_action";
import * as oSpreadsheet from "@odoo/o-spreadsheet";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

const { topbarMenuRegistry } = oSpreadsheet.registries;
const DASHBOARD_PROMPT_TITLE = _t("Name your dashboard and select its section");
const PROMOTE_WIZARD_MODEL = "spreadsheet.document.to.dashboard";

const dashboardPromotionMethods = {
    canAddToDashboard() {
        return Boolean(
            this.serverData &&
                this.serverData.can_add_to_dashboard &&
                !this.state.isArchived &&
                !this.state.isFrozen
        );
    },

    async addToDashboard() {
        if (!this.model || !this.canAddToDashboard()) {
            return;
        }
        const exported = JSON.stringify(this.model.exportData());
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: DASHBOARD_PROMPT_TITLE,
            res_model: PROMOTE_WIZARD_MODEL,
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_document_id: this.spreadsheetId,
                default_name: this.state.spreadsheetName || _t("Dashboard"),
                default_spreadsheet_data: exported,
            },
        });
    },
};

patch(SpreadsheetAction.prototype, dashboardPromotionMethods);

topbarMenuRegistry.addChild(
    "add_document_to_dashboard",
    ["file"],
    {
        name: _t("Add to Dashboard"),
        sequence: 80,
        separator: true,
        isVisible(env) {
            const custom = env && env.model && env.model.config && env.model.config.custom;
            const host = custom && custom.spreadsheetAction;
            return Boolean(host && !env.isSmall && host.canAddToDashboard && host.canAddToDashboard());
        },
        execute(env) {
            const host = env.model.config.custom.spreadsheetAction;
            return host.addToDashboard();
        },
        icon: "spreadsheet_dashboard_documents.Icon.DASHBOARD",
    },
    { force: true }
);
