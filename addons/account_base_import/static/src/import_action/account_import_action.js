// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { ImportAction } from '@base_import/import_action/import_action';
import { registry } from "@web/core/registry";

export function useAccountMoveLineImportModel(model) {
    if (!model || model.resModel !== "account.move.line") {
        return;
    }
    for (const fieldName of ["journal_id", "account_id", "partner_id"]) {
        model.setOption("name_create_enabled_fields", true, fieldName);
    }
}

export class AccountImportAction
    extends ImportAction {
    static template = "ImportAction";
    static path = "account_import";

    async onWillStart() {
        const result = await super.onWillStart(...arguments);
        useAccountMoveLineImportModel(this.model);
        return result;
    }
}

registry
    .category('actions')
    .add('account_import_action', AccountImportAction);
