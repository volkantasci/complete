// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { describe, expect, test } from "@odoo/hoot";
import { FSMProductCatalogKanbanController } from "@planning_field_service_sale_timesheet/product_catalog/kanban_controller";
import "@planning_field_service_sale_timesheet_barcodes/fsm_catalog_barcode_patch";

describe.current.tags("headless");

function makeController({ barcodeResponses = [], isFSM = true, records = [] } = {}) {
    const notifications = [];
    const actions = [];
    let calls = 0;
    const controller = Object.create(FSMProductCatalogKanbanController.prototype);
    Object.assign(controller, {
        isFSM,
        orderId: 7,
        orm: {
            async call(model, method, args) {
                expect(model).toBe("planning.slot");
                expect(method).toBe("action_fsm_add_product_from_barcode");
                const response = barcodeResponses[calls++];
                return typeof response === "function" ? response(...args) : response;
            },
        },
        fsmNotification: {
            add(message, options) {
                notifications.push({ message, options });
            },
        },
        actionService: {
            async doAction(action) {
                actions.push(action);
            },
        },
        model: {
            root: { records },
            notify() {
                this.notified = true;
            },
        },
        refreshOrderSummary() {
            this.refreshed = true;
        },
    });
    return { controller, notifications, actions, calls: () => calls };
}

test("R32: matched barcode updates product catalog quantity and refreshes the summary", async () => {
    const record = { resId: 42, productCatalogData: { quantity: 1, price: 20, subtotal: 20 } };
    const { controller } = makeController({
        barcodeResponses: [{ product_id: 42, quantity: 7, price: 20, subtotal: 140 }],
        records: [record],
    });
    const res = await controller.onScanProductBarcode("FSM-PACK6-001");
    expect(res.quantity).toBe(7);
    expect(record.productCatalogData.quantity).toBe(7);
    expect(record.productCatalogData.subtotal).toBe(140);
    expect(controller.model.notified).toBe(true);
    expect(controller.refreshed).toBe(true);
});

test("R32: unknown barcode shows a warning notification and changes nothing", async () => {
    const { controller, notifications } = makeController({
        barcodeResponses: [
            {
                type: "ir.actions.client",
                tag: "display_notification",
                params: { type: "warning", message: "No product matches barcode X" },
            },
        ],
    });
    const res = await controller.onScanProductBarcode("X");
    expect(res.tag).toBe("display_notification");
    expect(notifications.length).toBe(1);
    expect(notifications[0].options.type).toBe("warning");
    expect(notifications[0].message).toBe("No product matches barcode X");
});

test("R32: tracked product opens the stock tracking wizard action", async () => {
    const { controller, actions } = makeController({
        barcodeResponses: [
            {
                type: "ir.actions.act_window",
                res_model: "field.service.stock.tracking",
                res_id: 5,
            },
        ],
    });
    const res = await controller.onScanProductBarcode("FSM-TRACKED");
    expect(res.res_model).toBe("field.service.stock.tracking");
    expect(actions.length).toBe(1);
});

test("R32: non-field-service catalogs ignore barcode scans", async () => {
    const { controller, calls } = makeController({ isFSM: false });
    const res = await controller.onScanProductBarcode("FSM-FILTER-001");
    expect(res).toBe(false);
    expect(calls()).toBe(0);
});
