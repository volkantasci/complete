// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import {
    WsPropertiesField,
    wsPropertiesField,
} from "@worksheet/components/worksheet_properties_field";

export class FieldServiceWorksheetPropertiesField extends WsPropertiesField {
    static template = "worksheet.WsPropertiesField";
}

export const fieldServiceWorksheetPropertiesField =
    // extended properties field definition
    {
        ...wsPropertiesField,
        component: FieldServiceWorksheetPropertiesField,
        displayName: _t("Field Service Worksheet Properties"),
    };

registry.category("fields").add(
    "field_service_worksheet_properties",
    fieldServiceWorksheetPropertiesField
);
