// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onMounted, onWillDestroy, proxy, usePlugin } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import { playBarcodeSound } from "./barcode_sound";

export class BarcodePickingTypeKanbanController extends KanbanController {
    static template = "stock_barcode.BarcodeKanbanView";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.barcodePlugin = usePlugin(BarcodePlugin);
        this.isPickingList = false;
        this.cbState = proxy({
            manualOpen: false,
            manualCode: "",
        });
        this._onScanned = (ev) => {
            const code = ev.detail && ev.detail.barcode;
            if (code) {
                this.handleBarcode(code);
            }
        };
        onMounted(() => {
            this.barcodePlugin.bus.addEventListener("barcode_scanned", this._onScanned);
        });
        onWillDestroy(() => {
            this.barcodePlugin.bus.removeEventListener("barcode_scanned", this._onScanned);
        });
    }

    toggleManualScan() {
        this.cbState.manualOpen = !this.cbState.manualOpen;
        this.cbState.manualCode = "";
    }

    onManualCodeInput(ev) {
        this.cbState.manualCode = ev.target.value;
    }

    async submitManualScan(ev) {
        ev.preventDefault();
        const code = (this.cbState.manualCode || "").trim();
        if (!code) {
            return;
        }
        this.cbState.manualCode = "";
        this.cbState.manualOpen = false;
        await this.handleBarcode(code);
    }

    async handleBarcode(barcode) {
        const res = await rpc("/stock_barcode/scan_from_main_menu", { barcode });
        if (res && res.action) {
            playBarcodeSound("success");
            await this.actionService.doAction(res.action);
        } else if (res && res.warning) {
            playBarcodeSound("error");
            this.notification.add(res.warning, { type: "danger" });
        }
    }

    async openRecord(record) {
        const wh = record.data.warehouse_id && record.data.warehouse_id[1];
        const title = wh ? `${wh}: ${record.data.name}` : record.data.name;
        await this.actionService.doAction("stock_barcode.stock_picking_action_kanban", {
            additionalContext: {
                default_picking_type_id: record.resId,
                search_default_picking_type_id: record.resId,
                search_default_to_do_transfers: 1,
                search_default_available: 1,
            },
            props: {
                domain: [["picking_type_id", "=", record.resId]],
            },
            clearBreadcrumbs: false,
            name: title,
        });
    }
}

export class BarcodePickingKanbanController extends KanbanController {
    static template = "stock_barcode.BarcodeKanbanView";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.barcodePlugin = usePlugin(BarcodePlugin);
        this.isPickingList = true;
        this.cbState = proxy({
            manualOpen: false,
            manualCode: "",
        });
        this._onScanned = (ev) => {
            const code = ev.detail && ev.detail.barcode;
            if (code) {
                this.handleBarcode(code);
            }
        };
        onMounted(() => {
            this.barcodePlugin.bus.addEventListener("barcode_scanned", this._onScanned);
        });
        onWillDestroy(() => {
            this.barcodePlugin.bus.removeEventListener("barcode_scanned", this._onScanned);
        });
    }

    toggleManualScan() {
        this.cbState.manualOpen = !this.cbState.manualOpen;
        this.cbState.manualCode = "";
    }

    onManualCodeInput(ev) {
        this.cbState.manualCode = ev.target.value;
    }

    async submitManualScan(ev) {
        ev.preventDefault();
        const code = (this.cbState.manualCode || "").trim();
        if (!code) {
            return;
        }
        this.cbState.manualCode = "";
        this.cbState.manualOpen = false;
        await this.handleBarcode(code);
    }

    async handleBarcode(barcode) {
        const ptypeId = this.props.context && this.props.context.default_picking_type_id;
        const res = await this.orm.call("stock.picking", "filter_on_barcode", [barcode], {
            picking_type_id: ptypeId || false,
        });
        if (res && res.picking_ids) {
            playBarcodeSound("success");
            await this.model.load({ domain: [["id", "in", res.picking_ids]] });
        } else if (res && res.warning) {
            playBarcodeSound("error");
            this.notification.add(res.warning.message, {
                title: res.warning.title,
                type: "danger",
            });
        }
    }

    async createRecord() {
        const ptypeId = this.props.context && this.props.context.default_picking_type_id;
        const action = await this.orm.call("stock.picking", "action_open_new_picking", [], {
            picking_type_id: ptypeId || false,
        });
        await this.actionService.doAction(action);
    }

    async openRecord(record) {
        await this.actionService.doAction({
            type: "ir.actions.client",
            tag: "stock_barcode_client_action",
            target: "fullscreen",
            params: {
                model: "stock.picking",
                res_id: record.resId,
                active_id: record.resId,
            },
        });
    }
}

registry.category("views").add("stock_barcode_picking_type_kanban", {
    ...kanbanView,
    Controller: BarcodePickingTypeKanbanController,
});

registry.category("views").add("stock_barcode_picking_kanban", {
    ...kanbanView,
    Controller: BarcodePickingKanbanController,
});
