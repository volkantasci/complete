// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Many2OneField, many2OneField } from "@web/views/fields/many2one/many2one_field";

export class Many2OneSpreadsheetField extends Many2OneField {
    setup() {
        super.setup();
        this._spAction = useService("action");
        this._spOrm = useService("orm");
    }

    async quickCreate(name) {
        const resModel = this.relation;
        const action = await this._spOrm.call(resModel, "action_open_new_spreadsheet", [
            { name },
        ]);
        const newId = action && action.params && action.params.spreadsheet_id;
        if (newId) {
            await this.props.record.update({ [this.props.name]: { id: newId, display_name: name } });
            await this.props.record.save();
            await this._spAction.doAction(action);
        }
    }
}

registry.category("fields").add("many2one_spreadsheet", {
    ...many2OneField,
    component: Many2OneSpreadsheetField,
});
