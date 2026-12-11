// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";

patch(StockBarcodeClientAction.prototype, {
    get extraPrintButtons() {
        const inherited = [...super.extraPrintButtons];
        const header = this.state.picking || {};
        if (this.isInventory || this.isManufacturing || header.picking_type_code !== "outgoing") {
            return inherited;
        }
        const entryKey = this.isBatch ? "cmr_batch" : "cmr";
        const alreadyListed = inherited.some((item) => item.key === entryKey);
        if (!alreadyListed) {
            inherited.push({
                key: entryKey,
                label: "Print CMR",
                method: this.isBatch ? "action_print_cmr_batch" : "action_print_cmr",
                css_class: this.isBatch ? "o_print_cmr_batch" : "o_print_cmr",
                builtin: false,
            });
        }
        return inherited;
    },
});
