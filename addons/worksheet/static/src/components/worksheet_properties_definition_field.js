// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import {
    PropertiesDefinitionField,
    propertiesDefinitionField,
} from "@web/views/fields/properties/properties_definition_field";
import { PROPERTIES_INFO } from "@web/views/fields/properties/property_definition";

export class WsPropertiesDefinitionField extends PropertiesDefinitionField {
    static template = "worksheet.WsPropertiesDefinitionField";

    setup() {
        super.setup();
        if (!this.props.readonly) {
            this.state.isInEditMode = true;
            this.state.canChangeDefinition = true;
        }
    }

    get definitionRecordId() {
        return this.props.record.resId || this.props.record.data.id;
    }

    get showUnsavedAddButton() {
        return (
            !this.props.readonly &&
            this.propertiesList.length === 0 &&
            (!this.state.isInEditMode || !this.definitionRecordId)
        );
    }

    getTypeIconSrc(propType) {
        const key = propType in PROPERTIES_INFO ? propType : "char";
        return `/web/static/src/views/fields/properties/icons/${key}.png`;
    }

    getTypeCaption(propType) {
        return PROPERTIES_INFO[propType]?.label || propType || _t("Text");
    }

    async onCreateInitialProperty() {
        if (this.props.readonly) {
            return;
        }
        const saved = await this.props.record.save();
        if (!saved) {
            return;
        }
        const allowed = this.state.canChangeDefinition || (await this.checkDefinitionWriteAccess());
        this.state.canChangeDefinition = Boolean(allowed);
        if (!allowed) {
            this.notification.add(this._getPropertyEditWarningText(), { type: "warning" });
            return;
        }
        this.setEditMode(true);
        if (this.propertiesList.length === 0) {
            const code = this.generatePropertyName("char");
            this.initialValues[code] = { name: code, type: "char" };
            this.openPropertyDefinition = code;
            await this.props.record.update({
                [this.props.name]: [{ name: code, string: _t("Property 1"), type: "char" }],
            });
        }
    }
}

export const wsPropertiesDefinitionField = {
    ...propertiesDefinitionField,
    component: WsPropertiesDefinitionField,
    displayName: _t("Worksheet Properties Definition"),
    extractProps(fieldInfo, dynamicInfo) {
        const extracted = propertiesDefinitionField.extractProps(fieldInfo, dynamicInfo);
        return {
            ...extracted,
            editMode: true,
        };
    },
};

registry.category("fields").add("worksheet_properties_definition", wsPropertiesDefinitionField);
