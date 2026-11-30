// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillStart, onWillUnmount, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

export class CompleteStockBarcodeApp extends Component {
    static template = "stock_barcode.CompleteStockBarcodeApp";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.action = useService("action");

        this.state = proxy({
            screen: "home", // home | list | picking | inventory
            loading: true,
            dashboard: { company_name: "", operation_types: [], ready_pickings: [] },
            selectedType: null,
            pickings: [],
            picking: null,
            activeLocationId: false,
            activeLocationName: "",
            inventory: { active_location_id: false, active_location_name: "", locations: [], quants: [] },
            manualBarcode: "",
            lastFeedback: null,
        });

        this._scanBuffer = "";
        this._scanTimer = null;
        this._onKeydown = this._handleKeydown.bind(this);

        onWillStart(async () => {
            const pickingId = this.props.action?.params?.picking_id;
            await this.loadDashboard();
            if (pickingId) {
                await this.openPicking(pickingId);
            }
        });

        onMounted(() => {
            window.addEventListener("keydown", this._onKeydown);
        });

        onWillUnmount(() => {
            window.removeEventListener("keydown", this._onKeydown);
            if (this._scanTimer) {
                clearTimeout(this._scanTimer);
            }
        });
    }

    _handleKeydown(ev) {
        const tag = (ev.target?.tagName || "").toUpperCase();
        if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
            return;
        }
        if (ev.key === "Enter" && this._scanBuffer.length >= 3) {
            const code = this._scanBuffer;
            this._scanBuffer = "";
            this.submitBarcode(code);
            ev.preventDefault();
            return;
        }
        if (ev.key.length === 1 && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
            this._scanBuffer += ev.key;
            clearTimeout(this._scanTimer);
            this._scanTimer = setTimeout(() => {
                this._scanBuffer = "";
            }, 300);
        }
    }

    async loadDashboard() {
        this.state.loading = true;
        try {
            this.state.dashboard = await this.orm.call(
                "stock.picking",
                "complete_barcode_dashboard",
                []
            );
            this.state.screen = "home";
            this.state.picking = null;
            this.state.activeLocationId = false;
            this.state.activeLocationName = "";
        } finally {
            this.state.loading = false;
        }
    }

    async openOperationType(opType) {
        this.state.loading = true;
        try {
            this.state.selectedType = opType;
            this.state.pickings = await this.orm.call(
                "stock.picking",
                "complete_barcode_list_pickings",
                [opType.id]
            );
            this.state.screen = "list";
        } finally {
            this.state.loading = false;
        }
    }

    async openPicking(pickingId) {
        this.state.loading = true;
        try {
            this.state.picking = await this.orm.call(
                "stock.picking",
                "complete_barcode_get_picking_state",
                [pickingId]
            );
            this.state.screen = "picking";
            this.state.lastFeedback = null;
        } finally {
            this.state.loading = false;
        }
    }

    async openInventory(locationId = false) {
        this.state.loading = true;
        try {
            this.state.inventory = await this.orm.call(
                "stock.quant",
                "complete_barcode_inventory_state",
                [locationId]
            );
            this.state.screen = "inventory";
            this.state.lastFeedback = null;
        } finally {
            this.state.loading = false;
        }
    }

    onManualInput(ev) {
        this.state.manualBarcode = ev.target.value;
    }

    onManualSubmit(ev) {
        ev.preventDefault();
        const code = (this.state.manualBarcode || "").trim();
        if (!code) {
            return;
        }
        this.state.manualBarcode = "";
        this.submitBarcode(code);
    }

    async submitBarcode(code) {
        if (this.state.screen === "picking" && this.state.picking) {
            const res = await this.orm.call(
                "stock.picking",
                "complete_barcode_scan",
                [this.state.picking.id, code, this.state.activeLocationId]
            );
            this.state.picking = res.picking;
            if (res.active_location_id) {
                this.state.activeLocationId = res.active_location_id;
                this.state.activeLocationName = res.active_location_name;
            }
            this.state.lastFeedback = { status: res.status, message: res.message };
            this.notification.add(res.message, { type: res.status === "warning" ? "warning" : "success" });
            return;
        }

        if (this.state.screen === "inventory") {
            const res = await this.orm.call(
                "stock.quant",
                "complete_barcode_inventory_scan",
                [code, this.state.inventory.active_location_id, 1.0]
            );
            this.state.inventory = res.inventory;
            this.state.lastFeedback = { status: res.status, message: res.message };
            this.notification.add(res.message, { type: res.status === "warning" ? "warning" : "success" });
            return;
        }

        // Home or list screen: jump directly to matching picking or operation type
        const matchPicking = (this.state.dashboard.ready_pickings || []).find(
            (p) => p.name === code || p.origin === code
        );
        if (matchPicking) {
            await this.openPicking(matchPicking.id);
            return;
        }
        const matchType = (this.state.dashboard.operation_types || []).find(
            (t) => t.barcode === code
        );
        if (matchType) {
            await this.openOperationType(matchType);
            return;
        }
        this.notification.add(`No transfer matched barcode "${code}".`, { type: "warning" });
    }

    async adjustLine(line, delta) {
        if (!this.state.picking) {
            return;
        }
        const res = await this.orm.call(
            "stock.picking",
            "complete_barcode_adjust_line",
            [this.state.picking.id, line.id || false, line.move_id || false, delta]
        );
        this.state.picking = res.picking;
    }

    async putInPack() {
        if (!this.state.picking) {
            return;
        }
        const res = await this.orm.call(
            "stock.picking",
            "complete_barcode_put_in_pack",
            [this.state.picking.id]
        );
        this.state.picking = res.picking;
        this.state.lastFeedback = { status: res.status, message: res.message };
        this.notification.add(res.message, { type: "success" });
    }

    async validatePicking() {
        if (!this.state.picking) {
            return;
        }
        const res = await this.orm.call(
            "stock.picking",
            "complete_barcode_validate",
            [this.state.picking.id]
        );
        this.state.picking = res.picking;
        this.state.lastFeedback = { status: res.status, message: res.message };
        this.notification.add(res.message, { type: "success" });
    }

    async applyInventory() {
        const res = await this.orm.call(
            "stock.quant",
            "complete_barcode_inventory_apply",
            [this.state.inventory.active_location_id]
        );
        this.state.inventory = res.inventory;
        this.state.lastFeedback = { status: res.status, message: res.message };
        this.notification.add(res.message, { type: "success" });
    }

    onInventoryLocationChange(ev) {
        const locId = parseInt(ev.target.value, 10) || false;
        this.openInventory(locId);
    }

    get progressPercent() {
        const p = this.state.picking;
        if (!p || !p.total_demand) {
            return p && p.total_done > 0 ? 100 : 0;
        }
        return Math.min(100, Math.round((p.total_done / p.total_demand) * 100));
    }
}

registry.category("actions").add("complete_stock_barcode_app", CompleteStockBarcodeApp);
