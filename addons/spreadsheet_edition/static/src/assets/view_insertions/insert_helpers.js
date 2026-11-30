// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { session } from "@web/session";
import { SpreadsheetSelectorDialog } from "../spreadsheet_selector_dialog/spreadsheet_selector_dialog";

export const selectorCreateHandlerRegistry = registry.category(
    "spreadsheet_selector_create_handler"
);

export function canInsertInSpreadsheet() {
    return Boolean(session && session.can_insert_in_spreadsheet);
}

const TYPE_TO_CALLBACK = {
    PIVOT: "insertPivot",
    LIST: "insertList",
    CHART: "insertChart",
    LINK: "insertLink",
};

export function openSpreadsheetSelector({
    env,
    dialogService,
    actionService,
    orm,
    type,
    name,
    threshold = 20,
    buildInitParams,
}) {
    const callbackKey = TYPE_TO_CALLBACK[type] || "insertLink";
    dialogService.add(SpreadsheetSelectorDialog, {
        type,
        name,
        threshold,
        onConfirm: async ({ model, spreadsheetId, name: finalName, threshold: finalThreshold }) => {
            const initParams = buildInitParams({
                name: finalName,
                threshold: finalThreshold,
            });
            const initCallback = { key: callbackKey, params: initParams };

            if (spreadsheetId) {
                const action = await orm.call(model, "action_open_spreadsheet", [spreadsheetId]);
                action.params = {
                    ...(action.params || {}),
                    initCallback,
                    is_new_spreadsheet: false,
                };
                await actionService.doAction(action);
                return;
            }

            // Custom creation handler (e.g. Blank dashboard quick-create modal)
            if (selectorCreateHandlerRegistry.contains(model)) {
                const handler = selectorCreateHandlerRegistry.get(model);
                await handler({
                    env,
                    dialogService,
                    actionService,
                    orm,
                    name: finalName,
                    initCallback,
                });
                return;
            }

            const action = await orm.call(model, "action_open_new_spreadsheet", []);
            action.params = {
                ...(action.params || {}),
                initCallback,
                is_new_spreadsheet: true,
            };
            await actionService.doAction(action);
        },
    });
}
