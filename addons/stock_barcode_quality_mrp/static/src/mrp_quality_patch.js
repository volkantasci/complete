// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";

patch(StockBarcodeClientAction.prototype, {
    get displayValidateButton() {
        if (this.isManufacturing && this.state.picking && this.state.picking.quality_check_todo) {
            return false;
        }
        return super.displayValidateButton;
    },

    get qualityCheckRpcMethod() {
        if (this.isManufacturing) {
            return "check_quality";
        }
        return super.qualityCheckRpcMethod;
    },
});
