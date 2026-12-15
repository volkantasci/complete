// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import {
    Many2OneField,
    many2OneFieldProps,
} from "@web/views/fields/many2one/many2one_field";
import { useProps } from "@odoo/owl";

export class WorksheetTemplateMany2One extends Many2OneField {  // template field
    props = useProps({ ...many2OneFieldProps });

    get templateIcon() {
        return "design_services";
    }
}

export const worksheetTemplateMany2OneField = {
    component: WorksheetTemplateMany2One,
    displayName: "Worksheet Template",
    supportedTypes: ["many2one"],
    relation: "worksheet.template",
};

registry.category("fields").add("worksheet_template_many2one", worksheetTemplateMany2OneField);
