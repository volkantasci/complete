// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onMounted, onWillDestroy, usePlugin } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Mutex } from "@web/core/utils/concurrency";
import { patch } from "@web/core/utils/patch";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import { ManualBarcodeScanner as FsmManualBarcodeScanner } from "@barcodes/components/manual_barcode";
import { FSMProductCatalogKanbanController } from "@planning_field_service_sale_timesheet/product_catalog/kanban_controller";

const FSM_BARCODE_RPC = "action_fsm_add_product_from_barcode";

patch(FSMProductCatalogKanbanController.prototype, {  // scan button support
    setup() {
        super.setup(...arguments);
        this.fsmDialog = useService("dialog");
        this.fsmNotification = useService("notification");
        this.fsmBarcodeMutex = new Mutex();
        this.barcodePlugin = null;
        try {
            this.barcodePlugin = usePlugin(BarcodePlugin);
        } catch {
            this.barcodePlugin = null;
        }
        this._onFsmBarcodeScanned = (ev) => {
            const code = ev?.detail?.barcode;
            if (code && this.isFSM) {
                this.fsmBarcodeMutex.exec(() => this.onScanProductBarcode(code));
            }
        };
        onMounted(() => {
            if (this.barcodePlugin?.bus) {
                this.barcodePlugin.bus.addEventListener("barcode_scanned", this._onFsmBarcodeScanned);
            }
        });
        onWillDestroy(() => {
            if (this.barcodePlugin?.bus) {
                this.barcodePlugin.bus.removeEventListener("barcode_scanned", this._onFsmBarcodeScanned);
            }
        });
    },

    get fsmScanAvailable() {
        return Boolean(this.isFSM);
    },

    async onClickScan() {
        if (!this.isFSM) {
            return;
        }
        this.fsmDialog.add(FsmManualBarcodeScanner, {
            placeholder: _t("Scan or enter a barcode"),
            onResult: (result) => {
                if (result) {
                    this.fsmBarcodeMutex.exec(() => this.onScanProductBarcode(result));
                }
            },
            onError: () => {
                this.fsmNotification.add(_t("The barcode scanner could not be started."), {
                    type: "warning",
                });
            },
        });
    },

    async onScanProductBarcode(barcode) {
        if (!this.isFSM || !barcode) {
            return false;
        }
        const res = await this.orm.call(
            "planning.slot",
            FSM_BARCODE_RPC,
            [[this.orderId], barcode]
        );
        if (!res) {
            return false;
        }
        if (res.type === "ir.actions.act_window") {
            await this.actionService.doAction(res);
            return res;
        }
        if (res.type === "ir.actions.client" && res.tag === "display_notification") {
            this.fsmNotification.add(res.params?.message || _t("Barcode not recognized"), {
                type: res.params?.type || "warning",
            });
            return res;
        }
        if (res.product_id) {
            const record = this.model.root.records.find(
                (rec) => rec.resId === res.product_id
            );
            if (record?.productCatalogData) {
                record.productCatalogData["quantity"] = res.quantity;
                if (res.price !== undefined) {
                    record.productCatalogData.price = res.price;
                }
                if (res.subtotal !== undefined) {
                    record.productCatalogData.subtotal = res.subtotal;
                }
            }
            this.model.notify();
            this.refreshOrderSummary?.();
        }
        return res;
    },
});

registry.category("services").add("fsm_catalog_barcode", {
    dependencies: ["orm", "notification", "action", "dialog"],
    start(env) {
        return {
            addFromBarcode(slotId, barcode) {
                return env.services.orm.call(
                    "planning.slot",
                    FSM_BARCODE_RPC,
                    [[slotId], barcode]
                );
            },
        };
    },
});
