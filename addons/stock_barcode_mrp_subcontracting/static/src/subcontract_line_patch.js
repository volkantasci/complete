// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";

patch(StockBarcodeClientAction.prototype, {
    async openSubcontractDetails(line) {
        if (!line || !line.move_id) {
            return;
        }
        try {
            const kwargs = line.lot_id ? { lot_id: line.lot_id } : {};
            const nextAction = await this.orm.call(
                "stock.move",
                "action_show_subcontract_details",
                [[line.move_id]],
                kwargs
            );
            if (nextAction && typeof nextAction === "object") {
                await this.action.doAction(nextAction, {
                    onClose: async () => {
                        await this.reloadData();
                    },
                });
            }
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) ||
                    "Could not open subcontracting order details."
            );
        }
    },
});
