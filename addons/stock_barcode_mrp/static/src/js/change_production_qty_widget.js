// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class ChangeProductionQty extends Component {
    static template = "stock_barcode_mrp.ChangeProductionQty";
    props = useProps(standardFieldProps);

    setup() {
        this.actionService = useService("action");
    }

    get formattedValue() {
        const raw = Number(this.props.record.data[this.props.name] || 0);
        return Number.isInteger(raw) ? String(raw) : String(Math.round(raw * 100) / 100);
    }

    async launchChangeQtyWizard() {
        await this.props.record.save();
        const moId = this.props.record.resId;
        if (!moId) {
            return;
        }
        await this.actionService.doAction("mrp.action_change_production_qty", {
            additionalContext: { default_mo_id: moId, active_id: moId },
            onClose: async () => {
                await this.props.record.load();
            },
        });
    }
}

registry.category("fields").add("change_production_qty", {
    component: ChangeProductionQty,
    supportedTypes: ["float"],
});
