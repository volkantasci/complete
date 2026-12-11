// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, useProps } from "@odoo/owl";

export class HeaderComponent extends Component {
    static template = "stock_barcode_mrp.HeaderComponent";
    props = useProps([
        "order",
        "showTracking",
        "showUom",
        "showPackages",
        "onGenerateLot",
        "onEditHeader",
        "onProduceRemaining",
    ]);

    formatNumber(val) {
        const num = Number(val || 0);
        return Number.isInteger(num) ? String(num) : String(Math.round(num * 100) / 100);
    }

    get isTracked() {
        const mode = this.props.order && this.props.order.product_tracking;
        return mode === "lot" || mode === "serial";
    }

    get remainingQty() {
        const target = Number((this.props.order && this.props.order.product_qty) || 0);
        const current = Number((this.props.order && this.props.order.qty_producing) || 0);
        return Math.max(0, Math.round((target - current) * 10000) / 10000);
    }

    get lotNames() {
        const raw = (this.props.order && this.props.order.lot_producing_ids) || [];
        return raw.map((entry) => entry.name).filter(Boolean);
    }

    get condensedLotLabel() {
        const names = this.lotNames;
        if (names.length > 5) {
            return `${names.slice(0, 3).join(", ")}, ..., ${names[names.length - 1]}`;
        }
        return names.join(", ");
    }

    get isOrderCompleted() {
        const ord = this.props.order || {};
        if (!ord.product_qty || Number(ord.qty_producing || 0) < Number(ord.product_qty)) {
            return false;
        }
        if (this.isTracked && this.lotNames.length === 0) {
            return false;
        }
        return true;
    }

    get counterColorClass() {
        const current = Number((this.props.order && this.props.order.qty_producing) || 0);
        if (this.isOrderCompleted) {
            return "o_cb_num_done";
        }
        return current <= 0 ? "o_cb_num_zero" : "o_cb_num_partial";
    }

    get showGenerateButton() {
        if (!this.props.showTracking || !this.isTracked) {
            return false;
        }
        const ord = this.props.order || {};
        if (ord.product_tracking === "lot") {
            return this.lotNames.length === 0;
        }
        return this.lotNames.length < Math.max(1, Math.ceil(Number(ord.product_qty || 0)));
    }
}
