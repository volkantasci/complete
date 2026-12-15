// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { Many2OneField, many2OneFieldProps } from "@web/views/fields/many2one/many2one_field";
import { useProps } from "@odoo/owl";

export class SlotSaleLineIdMany2OneField extends Many2OneField {
    props = useProps({ ...many2OneFieldProps });
}

registry.category("fields").add("slot_sale_line_id", {
    ...registry.category("fields").get("many2one"),
    component: SlotSaleLineIdMany2OneField,
});
