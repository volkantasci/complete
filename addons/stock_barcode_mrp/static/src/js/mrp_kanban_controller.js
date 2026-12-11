// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { BarcodePickingKanbanController } from "@stock_barcode/js/barcode_kanban";
import { playBarcodeSound } from "@stock_barcode/js/barcode_sound";

export class BarcodeMrpKanbanController extends BarcodePickingKanbanController {
    get scanBannerMode() {
        return "productions";
    }

    async handleBarcode(barcode) {
        const ptypeId = this.props.context && this.props.context.default_picking_type_id;
        const outcome = await this.orm.call("mrp.production", "filter_on_barcode", [barcode], {
            picking_type_id: ptypeId || false,
        });
        if (outcome && outcome.production_ids) {
            playBarcodeSound("success");
            await this.model.load({ domain: [["id", "in", outcome.production_ids]] });
        } else if (outcome && outcome.warning) {
            playBarcodeSound("error");
            this.notification.add(outcome.warning.message, {
                title: outcome.warning.title,
                type: "danger",
            });
        }
    }

    async createRecord() {
        const ptypeId = this.props.context && this.props.context.default_picking_type_id;
        const action = await this.orm.call(
            "mrp.production",
            "_get_new_production_client_action",
            [],
            { picking_type_id: ptypeId || false }
        );
        await this.actionService.doAction(action);
    }

    async openRecord(record) {
        await this.actionService.doAction({
            type: "ir.actions.client",
            tag: "stock_barcode_client_action",
            target: "fullscreen",
            params: {
                model: "mrp.production",
                res_id: record.resId,
                active_id: record.resId,
            },
        });
    }
}

registry.category("views").add("stock_barcode_mrp_kanban", {
    ...kanbanView,
    Controller: BarcodeMrpKanbanController,
});
