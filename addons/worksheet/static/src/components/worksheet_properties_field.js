// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { PropertiesField, propertiesField } from "@web/views/fields/properties/properties_field";

export class WsPropertiesField extends PropertiesField {
    static template = "worksheet.WsPropertiesField";

    get isEmptyReadState() {
        return !this.props.readonly && !this.state.isInEditMode && this.propertiesList.length === 0;
    }

    async onAddFirstProperty() {
        if (this.props.readonly) {
            return;
        }
        const saved = await this.props.record.save();
        if (!saved) {
            return;
        }
        let permitted = this.state.canChangeDefinition;
        if (!permitted) {
            permitted = await this.checkDefinitionWriteAccess();
            if (!permitted) {
                this.notification.add(this._getPropertyEditWarningText(), { type: "warning" });
                return;
            }
        }
        this.state.canChangeDefinition = true;
        this.setEditMode(true);
        if (this.propertiesList.length === 0) {
            await this.onPropertyCreate();
        }
    }
}

export const wsPropertiesField = {
    ...propertiesField,
    component: WsPropertiesField,
    displayName: _t("Worksheet Properties"),
};

registry.category("fields").add("worksheet_properties", wsPropertiesField);
