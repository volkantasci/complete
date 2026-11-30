// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { selectorPagesRegistry } from "@spreadsheet_edition/assets/spreadsheet_selector_dialog/spreadsheet_selector_dialog";
import { SpreadsheetSelectorPanel } from "@spreadsheet_edition/assets/spreadsheet_selector_dialog/spreadsheet_selector_panel";
import { selectorCreateHandlerRegistry } from "@spreadsheet_edition/assets/view_insertions/insert_helpers";

selectorPagesRegistry.add("dashboard_selector_panel", SpreadsheetSelectorPanel);

selectorCreateHandlerRegistry.add(
    "spreadsheet.dashboard",
    async ({ dialogService, actionService, orm, name, initCallback }) => {
        let viewId = false;
        try {
            const views = await orm.searchRead(
                "ir.ui.view",
                [
                    ["model", "=", "spreadsheet.dashboard"],
                    ["name", "=", "spreadsheet.dashboard.creation.dialog.form"],
                ],
                ["id"],
                { limit: 1 }
            );
            if (views && views[0]) {
                viewId = views[0].id;
            }
        } catch {
            viewId = false;
        }

        const dialogOptions = {
            resModel: "spreadsheet.dashboard",
            title: _t("Create a New Dashboard"),
            viewId,
            canExpand: false,
            context: { default_name: name || _t("New Dashboard") },
            onRecordSaved: async (savedRecord) => {
                if (!savedRecord || !savedRecord.resId) {
                    return;
                }
                const editAct = await orm.call(
                    "spreadsheet.dashboard",
                    "action_edit_dashboard",
                    [savedRecord.resId]
                );
                editAct.params = {
                    ...(editAct.params || {}),
                    initCallback,
                    is_new_spreadsheet: true,
                };
                await actionService.doAction(editAct);
            },
        };
        dialogService.add(FormViewDialog, dialogOptions);
    }
);
