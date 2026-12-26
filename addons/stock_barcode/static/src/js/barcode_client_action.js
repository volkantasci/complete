// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillDestroy, onWillStart, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import { playBarcodeSound, triggerHapticAndFlash } from "./barcode_sound";

const CLIENT_COMMANDS = {
    OCDMENU: "main_menu",
    OBTVALI: "validate",
    OBTPACK: "put_in_pack",
    OCDCANC: "cancel",
    OBTSCRA: "scrap",
    OBTRETU: "return_picking",
    OBTPRSL: "print_delivery_slip",
    OBTPROP: "print_picking_operations",
    OBTAPPLY: "inventory_apply",
    OBTWREV: "inventory_wait_review",
    OBTUPCK: "unpack",
    "O-CMD.VALIDATE": "validate",
    "O-CMD.PACK": "put_in_pack",
};

export class StockBarcodeClientAction extends Component {
    static template = "stock_barcode.ClientAction";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.barcodePlugin = usePlugin(BarcodePlugin);
        this.rootRef = signal(null);

        const params = (this.props.action && this.props.action.params) || {};
        const ctx = (this.props.action && this.props.action.context) || {};
        const model = params.model || this.props.action.res_model || "stock.picking";
        const resId = params.res_id || params.active_id || ctx.active_id || false;

        this.modelName = model;
        this.resId = resId;
        this.initialLineId = params.initial_line_id || null;
        this.actionContext = { ...ctx, ...(params.context || {}) };

        this.state = proxy({
            viewMode: "lines", // 'lines' | 'edit_line' | 'actions' | 'scrap'
            picking: {},
            config: {
                barcode_allow_extra_product: true,
                restrict_scan_source_location: "no",
                restrict_scan_product: false,
                restrict_scan_tracking_number: "optional",
                restrict_put_in_pack: "optional",
                restrict_scan_dest_location: "optional",
                barcode_validation_full: true,
                barcode_validation_all_product_packed: false,
                barcode_validation_after_dest_location: false,
                barcode_separator_regex: "[;,]",
                mute_sound: false,
            },
            groups: {
                group_stock_multi_locations: true,
                group_tracking_lot: true,
                group_production_lot: true,
                group_uom: true,
                group_tracking_owner: false,
                group_stock_sign_delivery: false,
                group_user_regular: true,
                group_mrp_byproducts: false,
            },
            nomenclature: { id: false, name: "", is_gs1: false },
            byproductLines: [],
            inByProductsMode: false,
            moHeaderForm: null,
            showExpectedQty: true,
            lines: [],
            locations: [],
            sourceLocationIds: [],
            destLocationIds: [],
            uoms: [],
            packages: [],
            owners: [],
            activeLocationId: false,
            altLocationConfirmedId: false,
            selectedLineId: null,
            scannedProductIds: [],
            noteDismissed: false,
            manualEntryOpen: false,
            manualCode: "",
            trackedBuffer: null,
            countEntireLocations: false,
            multiscanCurrent: 0,
            multiscanTotal: 0,
            editForm: null,
            editQuants: [],
            editPackagings: [],
            productQuery: "",
            productResults: [],
            scrapForm: { product_id: "", quantity: 1 },
            backorderDialog: null,
            inventoryConfirmOpen: false,
            inventoryReason: "Physical Inventory",
            siblingWarningDialog: null,
            zeroUncountedSiblings: false,
            extraProductsDialog: [],
            batchSuggestionDialog: null,
            putInPackPrompt: null,
            generateLotsModal: null,
            imageModal: null,
        });

        this._onScanned = (ev) => {
            const raw = ev.detail && ev.detail.barcode;
            if (raw) {
                this.processScanString(raw);
            }
        };

        onWillStart(async () => {
            await this.reloadData();
            if (this.initialLineId) {
                const line = this.state.lines.find((l) => l.id === this.initialLineId);
                if (line) {
                    this.state.selectedLineId = line.id;
                }
            }
        });

        onMounted(() => {
            this.barcodePlugin.bus.addEventListener("barcode_scanned", this._onScanned);
        });

        onWillDestroy(() => {
            this.barcodePlugin.bus.removeEventListener("barcode_scanned", this._onScanned);
        });
    }

    // ------------------------------------------------------------------
    // Computed getters
    // ------------------------------------------------------------------

    get isInventory() {
        return this.modelName === "stock.quant";
    }

    get isManufacturing() {
        return this.modelName === "mrp.production";
    }

    get isBatch() {
        return this.modelName === "stock.picking.batch";
    }

    get isInByProductsMode() {
        return Boolean(this.state.inByProductsMode);
    }

    get showScanBanner() {
        return !this.isInByProductsMode;
    }

    get activeLines() {
        return this.state.lines;
    }

    get groupByDestination() {
        return false;
    }

    get addLineButtonLabel() {
        return "Add Product";
    }

    get validateButtonLabel() {
        return "Validate";
    }

    get displayValidateButton() {
        return !this.isInByProductsMode;
    }

    get highlightValidateButton() {
        return this.isTransferAllComplete;
    }

    get displayQualityChecksButton() {
        return false;
    }

    get displayOnDemandQualityButton() {
        return false;
    }

    get displayRegisterByProductButton() {
        return false;
    }

    get showDestinationLocationOnLine() {
        return (
            !this.isInventory &&
            this.state.groups.group_stock_multi_locations &&
            this.state.picking.picking_type_code !== "outgoing"
        );
    }

    get showSourceLocationInEdit() {
        return (
            this.state.groups.group_stock_multi_locations &&
            (this.isInventory || this.state.picking.picking_type_code !== "incoming")
        );
    }

    get showDestLocationInEdit() {
        return (
            !this.isInventory &&
            this.state.groups.group_stock_multi_locations &&
            this.state.picking.picking_type_code !== "outgoing"
        );
    }

    get showSourcePackageInEdit() {
        return Boolean(this.state.groups.group_tracking_lot);
    }

    get showDestPackageInEdit() {
        return !this.isInventory && Boolean(this.state.groups.group_tracking_lot);
    }

    get showContainerPackageInEdit() {
        return !this.isInventory && Boolean(this.state.groups.group_tracking_lot);
    }

    get extraPrintButtons() {
        const list = (this.state.picking && this.state.picking.print_actions) || [];
        return list.filter((entry) => !entry.builtin);
    }

    get extraCommandMap() {
        return {};
    }

    get isClosedTransfer() {
        return !this.isInventory && ["done", "cancel"].includes(this.state.picking.state);
    }

    get mandatorySourceActive() {
        return (
            !this.isInventory &&
            this.state.groups.group_stock_multi_locations &&
            this.state.picking.picking_type_code !== "incoming" &&
            this.state.config.restrict_scan_source_location === "mandatory"
        );
    }

    get scanPromptIcon() {
        if (this.isInventory) {
            if (this.state.groups.group_stock_multi_locations && !this.state.activeLocationId && !this.state.selectedLineId) {
                return "location_on";
            }
            return "sell";
        }
        if (this.mandatorySourceActive && !this.state.activeLocationId) {
            return "logout";
        }
        if (this.isTransferAllComplete) {
            return "check_circle";
        }
        const sel = this.selectedLine;
        if (sel && this.isLotHighlight(sel)) {
            return "barcode";
        }
        return "sell";
    }

    get scanPromptText() {
        if (this.isInventory) {
            if (this.state.groups.group_stock_multi_locations && !this.state.activeLocationId && !this.state.selectedLineId) {
                return "Scan a location or product";
            }
            return "Scan a product";
        }
        if (this.mandatorySourceActive && !this.state.activeLocationId) {
            return "Scan the source location";
        }
        if (this.isTransferAllComplete) {
            return "All lines ready — tap Validate or scan Validate command";
        }
        const sel = this.selectedLine;
        if (sel && this.isLotHighlight(sel)) {
            return "Scan a lot or serial number";
        }
        if (this.state.activeLocationId) {
            return "Scan additional items, or scan another source location";
        }
        return "Scan a product";
    }

    get selectedLine() {
        if (this.state.selectedLineId === null) {
            return null;
        }
        return this.state.lines.find((l) => l.id === this.state.selectedLineId) || null;
    }

    lineGroupInfo(line) {
        if (this.groupByDestination) {
            return {
                locId: line.location_dest_id || 0,
                locName: line.location_dest_name || "",
                groupKey: `dest_${line.location_dest_id || 0}`,
            };
        }
        const locId = line.location_id || 0;
        return {
            locId,
            locName: line.location_name || "",
            groupKey: `loc_${locId}`,
        };
    }

    get groupedLines() {
        const groups = new Map();
        for (const line of this.activeLines) {
            const { locId, locName, groupKey } = this.lineGroupInfo(line);
            if (!groups.has(groupKey)) {
                const isUnexpected =
                    !this.isInventory &&
                    !this.groupByDestination &&
                    this.state.sourceLocationIds.length > 0 &&
                    locId > 0 &&
                    !this.state.sourceLocationIds.includes(locId);
                groups.set(groupKey, {
                    key: groupKey,
                    locationId: locId,
                    locationName: locName,
                    isActive: Boolean(this.state.activeLocationId && this.state.activeLocationId === locId),
                    isUnexpected,
                    lines: [],
                });
            }
            groups.get(groupKey).lines.push(line);
        }
        return Array.from(groups.values());
    }

    get isTransferAllComplete() {
        if (this.isInventory || !this.state.lines.length) {
            return false;
        }
        return this.state.lines.every((ln) => this.isTransferLineComplete(ln));
    }

    get isValidateDisabled() {
        if (this.isInventory || this.isClosedTransfer) {
            return true;
        }
        const anyDone = this.state.lines.some((ln) => ln.qty_done > 0);
        if (!anyDone && !this.state.config.barcode_validation_full && this.state.lines.length > 0) {
            return true;
        }
        return false;
    }

    get isPutInPackDisabled() {
        if (!this.state.config.restrict_scan_product) {
            return false;
        }
        return !this.state.lines.some((ln) => ln.qty_done > 0 && !ln.result_package_id);
    }

    get inventorySetCount() {
        return this.state.lines.filter((ln) => ln.inventory_quantity_set).length;
    }

    get inventoryAllCounted() {
        return this.state.lines.length > 0 && this.inventorySetCount === this.state.lines.length;
    }

    get hideDigipad() {
        return (
            this.state.editForm &&
            this.state.editForm.product_tracking === "serial" &&
            Boolean(this.state.editForm.lot_name)
        );
    }

    get digipadDiff() {
        if (!this.state.editForm) {
            return 0;
        }
        const target = this.isInventory
            ? Number(this.state.editForm.expected_qty || 0)
            : Number(this.state.editForm.demand || 0);
        const cur = Number(this.state.editForm.qty_done || 0);
        return Math.round((target - cur) * 10000) / 10000;
    }

    get digipadFulfillClass() {
        if (this.digipadDiff > 0) {
            return "btn-success text-white";
        }
        if (this.digipadDiff < 0) {
            return "btn-warning";
        }
        return "btn-outline-success";
    }

    get scrapProductOptions() {
        const seen = new Map();
        for (const ln of this.state.lines) {
            if (ln.product_id && !seen.has(ln.product_id)) {
                seen.set(ln.product_id, { id: ln.product_id, name: ln.product_name });
            }
        }
        return Array.from(seen.values());
    }

    // ------------------------------------------------------------------
    // Visual State Helpers
    // ------------------------------------------------------------------

    fmtQty(val) {
        const num = Number(val || 0);
        return Number.isInteger(num) ? String(num) : String(Math.round(num * 100) / 100);
    }

    isLineSelected(line) {
        return this.state.selectedLineId === line.id;
    }

    isLineLocked(line) {
        if (this.isInventory) {
            return false;
        }
        if (this.mandatorySourceActive) {
            if (!this.state.activeLocationId || line.location_id !== this.state.activeLocationId) {
                return true;
            }
        }
        if (
            this.state.config.restrict_scan_product &&
            line.product_barcode &&
            !this.state.scannedProductIds.includes(line.product_id) &&
            line.qty_done === 0
        ) {
            return true;
        }
        return false;
    }

    isTracked(line) {
        return Boolean(
            line && (line.product_tracking === "lot" || line.product_tracking === "serial")
        );
    }

    isTransferLineComplete(line) {
        if (line.demand <= 0 || line.qty_done < line.demand) {
            return false;
        }
        if (this.isTracked(line) && !line.lot_name) {
            return false;
        }
        return true;
    }

    isInventoryLineComplete(line) {
        return (
            line.inventory_quantity_set &&
            this.state.showExpectedQty &&
            Math.abs((line.counted_qty || 0) - (line.expected_qty || 0)) < 0.0001
        );
    }

    isTransferLineFaulty(line) {
        if (!line) {
            return false;
        }
        if ((line.demand || 0) <= 0 && (line.qty_done || 0) > 0) {
            return true;
        }
        return (line.qty_done || 0) > (line.demand || 0);
    }

    isInventoryLineFaulty(line) {
        return (
            line.inventory_quantity_set &&
            this.state.showExpectedQty &&
            Math.abs((line.counted_qty || 0) - (line.expected_qty || 0)) >= 0.0001
        );
    }

    isLotHighlight(line) {
        return (
            !this.isInventory &&
            this.state.groups.group_production_lot &&
            this.isTracked(line) &&
            !line.lot_name &&
            line.qty_done > 0
        );
    }

    canGenerateLots(line) {
        return (
            this.state.groups.group_production_lot &&
            this.isTracked(line) &&
            this.state.picking.use_create_lots &&
            this.state.config.restrict_scan_tracking_number !== "mandatory"
        );
    }

    transferRemaining(line) {
        return Math.max(0, Math.round(((line.demand || 0) - (line.qty_done || 0)) * 10000) / 10000);
    }

    inventoryRemaining(line) {
        const cur = line.inventory_quantity_set ? Number(line.counted_qty || 0) : 0;
        return Math.max(0, Math.round(((line.expected_qty || 0) - cur) * 10000) / 10000);
    }

    lineCardClasses(line) {
        const cls = [];
        if (this.isLineSelected(line)) {
            cls.push("o_cb_line_selected");
        }
        if (this.isInventory) {
            if (this.isInventoryLineComplete(line)) {
                cls.push("o_cb_line_done");
            } else if (this.isInventoryLineFaulty(line)) {
                cls.push("o_cb_line_faulty");
            }
        } else {
            if (this.isTransferLineComplete(line)) {
                cls.push("o_cb_line_done");
            } else if (this.isTransferLineFaulty(line)) {
                cls.push("o_cb_line_faulty");
            }
            if (this.isLineLocked(line)) {
                cls.push("o_cb_line_locked");
            }
        }
        return cls.join(" ");
    }

    transferNumeratorClass(line) {
        if (this.isTransferLineComplete(line)) {
            return "o_cb_num_done";
        }
        if (!line.qty_done) {
            return "o_cb_num_zero";
        }
        return "o_cb_num_partial";
    }

    inventoryNumeratorClass(line) {
        if (!line.inventory_quantity_set) {
            return "o_cb_num_zero";
        }
        if (this.isInventoryLineComplete(line)) {
            return "o_cb_num_done";
        }
        if (line.counted_qty === 0 && line.expected_qty > 0 && this.state.showExpectedQty) {
            return "text-danger";
        }
        return "o_cb_num_partial";
    }

    // ------------------------------------------------------------------
    // Data Load & Sync
    // ------------------------------------------------------------------

    async reloadData() {
        await this._withSaveLock(async () => {
            const res = await rpc("/stock_barcode/get_barcode_data", {
                model: this.modelName,
                res_id: this.resId || false,
                context: { ...(this.actionContext || {}), tz: this.userTz },
            });
            this.applyPayload(res);
        });
    }

    get userTz() {
        try {
            return Intl.DateTimeFormat().resolvedOptions().timeZone || false;
        } catch {
            return false;
        }
    }

    // ------------------------------------------------------------------
    // Serialised save queue (R27)
    // ------------------------------------------------------------------

    get savePending() {
        if (!this._saveQueue) {
            this._saveQueue = Promise.resolve();
            this._pendingSaves = 0;
        }
        return this._pendingSaves > 0;
    }

    async _withSaveLock(task) {
        if (!this._saveQueue) {
            this._saveQueue = Promise.resolve();
            this._pendingSaves = 0;
        }
        this._pendingSaves += 1;
        const previous = this._saveQueue;
        let release;
        this._saveQueue = new Promise((resolve) => {
            release = resolve;
        });
        try {
            await previous;
            return await task();
        } finally {
            this._pendingSaves -= 1;
            release();
        }
    }

    async saveBarcodeData(model, resId, writeVals) {
        return await this._withSaveLock(async () => {
            const params = {
                model,
                res_id: resId || false,
                write_vals: writeVals,
            };
            if (this.userTz) {
                params.tz = this.userTz;
            }
            const res = await rpc("/stock_barcode/save_barcode_data", params);
            this.applyPayload(res);
            return res;
        });
    }

    async callSave(method, args, kwargs) {
        return await this._withSaveLock(async () => {
            const res = await this.orm.call(method, args, kwargs);
            this.applyPayload(res);
            return res;
        });
    }

    applyPayload(res) {
        if (!res || !res.data) {
            return;
        }
        const d = res.data;
        if (d.res_id && !this.resId) {
            this.resId = d.res_id;
        }
        this.state.groups = { ...this.state.groups, ...(res.groups || {}) };
        this.state.config = { ...this.state.config, ...(d.config || {}) };
        if (d.nomenclature) {
            this.state.nomenclature = d.nomenclature;
        }
        this.state.lines = d.lines || [];
        this.state.byproductLines = d.byproduct_lines || [];
        this.state.locations = d.locations || [];
        this.state.uoms = d.uoms || [];
        this.state.packages = d.packages || [];
        this.state.owners = d.owners || [];
        if (this.isInventory) {
            this.state.showExpectedQty = d.show_quantity_count !== false;
        } else {
            this.state.picking = d.picking || {};
            this.state.sourceLocationIds = d.source_location_ids || [];
            this.state.destLocationIds = d.dest_location_ids || [];
        }
    }

    formatLineLotExpiry(_line) {
        return "";
    }

    async onActionWizardClosed() {
        await this.reloadData();
    }

    async parseIncomingBarcode(_code) {
        return false;
    }

    async runCustomPrintAction(btn) {
        if (!btn || !this.resId) {
            return;
        }
        try {
            if (btn.method) {
                const result = await this.orm.call(this.modelName, btn.method, [[this.resId]]);
                if (result && result.type) {
                    await this.action.doAction(result);
                }
            } else if (btn.report) {
                await this.printReport(btn.report);
            }
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Unable to print document.");
        }
    }

    // ------------------------------------------------------------------
    // Header & Sub-view Navigation
    // ------------------------------------------------------------------

    async onBack() {
        if (this.state.viewMode !== "lines") {
            this.state.viewMode = "lines";
            return;
        }
        if (this.isInventory) {
            await this.action.doAction("stock_barcode.stock_barcode_action_main_menu");
        } else {
            window.history.back();
        }
    }

    openTransferDetails() {
        if (this.isInventory || !this.resId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: this.modelName,
            res_id: this.resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openActionsSheet() {
        this.state.viewMode = "actions";
    }

    closeSubView() {
        this.state.viewMode = "lines";
        this.state.editForm = null;
    }

    dismissNote() {
        this.state.noteDismissed = true;
    }

    toggleManualEntry() {
        this.state.manualEntryOpen = !this.state.manualEntryOpen;
        this.state.manualCode = "";
    }

    onManualCodeChange(ev) {
        this.state.manualCode = ev.target.value;
    }

    async submitManualCode(ev) {
        ev.preventDefault();
        const code = (this.state.manualCode || "").trim();
        if (!code) {
            return;
        }
        this.state.manualCode = "";
        this.state.manualEntryOpen = false;
        await this.processScanString(code);
    }

    clearTrackedBuffer() {
        this.state.trackedBuffer = null;
    }

    // ------------------------------------------------------------------
    // Core Scan Engine (Multiscan R1, Commands A16, Locations R2, Products, Lots, Packages)
    // ------------------------------------------------------------------

    async processScanString(raw) {
        if (this.isClosedTransfer) {
            return;
        }
        const sep = this.state.config.barcode_separator_regex || "[;,]";
        let parts = [raw];
        try {
            const rx = new RegExp(sep);
            parts = raw.split(rx).map((s) => s.trim()).filter(Boolean);
        } catch {
            parts = [raw.trim()].filter(Boolean);
        }
        if (!parts.length) {
            return;
        }
        this.state.multiscanTotal = parts.length;
        this.state.multiscanCurrent = 0;
        try {
            for (const code of parts) {
                this.state.multiscanCurrent += 1;
                await this.handleSingleBarcode(code);
            }
        } finally {
            this.state.multiscanTotal = 0;
            this.state.multiscanCurrent = 0;
        }
    }

    notifyError(message) {
        playBarcodeSound("error", this.state.config.mute_sound);
        this.notification.add(message, { type: "danger" });
    }

    notifySuccess(message) {
        playBarcodeSound("success", this.state.config.mute_sound);
        triggerHapticAndFlash(this.rootRef());
        if (message) {
            this.notification.add(message, { type: "success" });
        }
    }

    async handleSingleBarcode(code) {
        const upper = code.toUpperCase();
        // 1. Operational command barcodes
        const extraCmds = this.extraCommandMap;
        const cmd =
            extraCmds[upper] ||
            CLIENT_COMMANDS[upper] ||
            (upper.startsWith("OBTRETU:") ? "return_picking" : null);
        if (cmd) {
            await this.executeCommand(cmd);
            return;
        }

        // 1b. Optional structured barcode hook (e.g., GS1 expiry AI 17 / AI 15)
        if (await this.parseIncomingBarcode(code)) {
            return;
        }

        // 2. Storage location match
        const loc = this.state.locations.find(
            (l) => l.barcode && l.barcode.toLowerCase() === code.toLowerCase()
        );
        if (loc) {
            await this.handleLocationScan(loc);
            return;
        }

        // 3. Enforce mandatory source location (R2)
        if (this.mandatorySourceActive && !this.state.activeLocationId) {
            const hintLoc = this.groupedLines[0] ? this.groupedLines[0].locationName : "a source location";
            this.notifyError(`Source location required. Scan ${hintLoc} before scanning items.`);
            return;
        }

        // 4. Package match
        if (this.state.groups.group_tracking_lot) {
            const pkg = this.state.packages.find(
                (p) => p.name && p.name.toLowerCase() === code.toLowerCase()
            );
            if (pkg) {
                await this.handlePackageScan(pkg);
                return;
            }
        }

        // 5. Lazy lookup product / lot / package on server
        const lookup = await rpc("/stock_barcode/get_specific_barcode_data", {
            barcodes_by_model: {
                "product.product": [code],
                "stock.lot": [code],
                "stock.package": [code],
            },
            fetch_quants: this.isInventory,
        });

        const products = (lookup && lookup["product.product"]) || [];
        if (products.length) {
            await this.handleProductScan(products[0]);
            return;
        }

        const lots = (lookup && lookup["stock.lot"]) || [];
        if (lots.length) {
            await this.handleLotScan(lots[0].name, lots[0].product_id);
            return;
        }

        const pkgs = (lookup && lookup["stock.package"]) || [];
        if (pkgs.length) {
            await this.handlePackageScan(pkgs[0]);
            return;
        }

        // If a tracked line is currently selected, treat unknown code as new lot/serial when allowed
        if (!this.isInventory && this.selectedLine && this.isTracked(this.selectedLine) && this.state.picking.use_create_lots) {
            await this.handleLotScan(code, this.selectedLine.product_id);
            return;
        }

        this.notifyError(`Unrecognized barcode: ${code}`);
    }

    async executeCommand(cmd) {
        if (cmd === "main_menu") {
            await this.action.doAction("stock_barcode.stock_barcode_action_main_menu");
        } else if (cmd === "validate") {
            if (this.isInventory) {
                await this.openInventoryConfirm();
            } else {
                await this.validateTransfer();
            }
        } else if (cmd === "put_in_pack" && !this.isInventory) {
            await this.putInPack();
        } else if (cmd === "cancel" && !this.isInventory) {
            await this.openCancelDialog();
        } else if (cmd === "scrap" && !this.isInventory) {
            this.openScrapView();
        } else if (cmd === "return_picking" && !this.isInventory) {
            await this.createReturnTransfer();
        } else if (cmd === "print_delivery_slip" && !this.isInventory) {
            await this.printReport("stock.action_report_delivery");
        } else if (cmd === "print_picking_operations" && !this.isInventory) {
            await this.printReport("stock.action_report_picking");
        } else if (cmd === "inventory_apply" && this.isInventory) {
            await this.applyInventoryNow();
        } else if (cmd === "inventory_wait_review" && this.isInventory) {
            await this.waitInventoryReview();
        }
    }

    _putInPackGuardActive() {
        if (this.isInventory || this.isManufacturing || this.isClosedTransfer) {
            return false;
        }
        if (!this.state.groups.group_tracking_lot) {
            return false;
        }
        if (this.state.config.restrict_put_in_pack !== "mandatory") {
            return false;
        }
        const sel = this.selectedLine;
        if (!sel) {
            return false;
        }
        return (sel.qty_done || 0) > 0 && !sel.result_package_id;
    }

    _openPutInPackPrompt() {
        this.state.putInPackPrompt = {
            line_id: this.selectedLine ? this.selectedLine.id : null,
            product_name: this.selectedLine ? this.selectedLine.product_name : "",
        };
        playBarcodeSound("notice", this.state.config.mute_sound);
    }

    closePutInPackPrompt() {
        this.state.putInPackPrompt = null;
    }

    async packFromPutInPackPrompt() {
        this.state.putInPackPrompt = null;
        await this.putInPack();
    }

    async handleLocationScan(loc) {
        if (this.isInventory) {
            this.state.activeLocationId = loc.id;
            if (this.state.countEntireLocations) {
                const extra = await this.orm.call(
                    "stock.location",
                    "get_counted_quant_data_records",
                    [[loc.id]]
                );
                const existingIds = new Set(this.state.lines.map((l) => l.id));
                for (const row of extra || []) {
                    if (!existingIds.has(row.id)) {
                        this.state.lines.push(row);
                    }
                }
            }
            this.notifySuccess();
            return;
        }
        // Put in Pack guard (R38): block a source/destination location scan while the
        // selected line still has a done quantity waiting to be packed.
        if (this._putInPackGuardActive()) {
            this._openPutInPackPrompt();
            return;
        }
        // Destination location scan on incoming/internal when picked lines exist
        const pcode = this.state.picking.picking_type_code;
        if (
            pcode !== "outgoing" &&
            this.state.config.restrict_scan_dest_location !== "no" &&
            this.state.destLocationIds.includes(loc.id) &&
            (pcode === "incoming" || this.state.lines.some((l) => l.qty_done > 0 && !l.location_processed))
        ) {
            const targets =
                this.state.config.restrict_scan_dest_location === "mandatory" && this.selectedLine
                    ? [this.selectedLine]
                    : this.state.lines.filter((l) => l.qty_done > 0 && !l.location_processed);
            for (const ln of targets) {
                await this.saveBarcodeData("stock.picking", this.resId, {
                    line_id: ln.id,
                    qty_done: ln.qty_done,
                    location_dest_id: loc.id,
                    location_processed: true,
                });
            }
            this.notifySuccess();
            return;
        }

        // Source location switch (also confirms alternate location on re-scan)
        if (this.state.activeLocationId === loc.id) {
            this.state.altLocationConfirmedId = loc.id;
        }
        this.state.activeLocationId = loc.id;
        this.notifySuccess();
    }

    async handlePackageScan(pkg) {
        if (this.isInventory) {
            const matching = this.state.lines.filter((l) => l.package_id === pkg.id);
            if (matching.length && matching.every((l) => l.inventory_quantity_set)) {
                this.notifyError(`Package ${pkg.name} has already been counted.`);
                return;
            }
            for (const ln of matching) {
                await this.saveBarcodeData("stock.quant", false, [
                    { id: ln.id, inventory_quantity: ln.expected_qty, inventory_quantity_set: true },
                ]);
            }
            this.notifySuccess();
            return;
        }
        try {
            await this.callSave("stock.picking", "cb_put_in_pack", [[this.resId]], {
                package_id: pkg.id,
            });
            this.notifySuccess();
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Could not pack items.");
        }
    }

    async handleProductScan(prod) {
        if (this.isInventory) {
            if (!prod.is_storable) {
                playBarcodeSound("error", this.state.config.mute_sound);
                this.notification.add("Only storable products can be inventoried.", { type: "warning" });
                return;
            }
            const locId = this.state.activeLocationId || (this.state.locations[0] && this.state.locations[0].id);
            const existing = this.state.lines.find(
                (l) => l.product_id === prod.id && (!locId || l.location_id === locId)
            );
            const nextQty = existing && existing.inventory_quantity_set ? existing.counted_qty + 1 : 1;
            const res = await rpc("/stock_barcode/save_barcode_data", {
                model: "stock.quant",
                write_vals: [
                    {
                        id: existing ? existing.id : false,
                        product_id: prod.id,
                        location_id: existing ? existing.location_id : locId,
                        inventory_quantity: nextQty,
                        inventory_quantity_set: true,
                    },
                ],
            });
            this.applyPayload(res);
            const updated = this.state.lines.find(
                (l) => l.product_id === prod.id && (!locId || l.location_id === locId)
            );
            if (updated) {
                this.state.selectedLineId = updated.id;
            }
            this.notifySuccess();
            return;
        }

        // Transfer product scan
        if (this._putInPackGuardActive()) {
            this._openPutInPackPrompt();
            return;
        }
        if (!this.state.scannedProductIds.includes(prod.id)) {
            this.state.scannedProductIds.push(prod.id);
        }
        const demandLine = this._findAbsorbingLine(prod.id);
        if (demandLine) {
            const nextQty = (demandLine.qty_done || 0) + 1;
            await this.saveBarcodeData("stock.picking", this.resId, {
                line_id: demandLine.id,
                qty_done: nextQty,
            });
            this.state.selectedLineId = demandLine.id;
            this.notifySuccess();
            return;
        }

        // Product reserved in a different location while mandatory source scan is active
        const otherLocLine = this.state.lines.find((l) => l.product_id === prod.id);
        if (otherLocLine && this.mandatorySourceActive && this.state.activeLocationId) {
            if (this.state.altLocationConfirmedId !== this.state.activeLocationId) {
                this.notifyError(
                    `${prod.name} is reserved in ${otherLocLine.location_name}. Re-scan the current location to confirm picking from here.`
                );
                return;
            }
        }

        // Unreserved / extra product handling
        if (!this.state.config.barcode_allow_extra_product && this.state.lines.length > 0) {
            this.notifyError(`${prod.name} is not expected on this operation.`);
            return;
        }

        // R28: the confirmation path (suggestion to batch or extra product dialog).
        const shouldConfirm =
            this.state.lines.length > 0 && this._askBeforeNewLinesCreation(prod);
        if (shouldConfirm) {
            if (!this._suggestToBatch(prod)) {
                this._addInConfirmationQueue(prod);
            }
            return;
        }

        // Empty transfer or confirmed alternate location -> create line directly
        await this.saveBarcodeData("stock.picking", this.resId, {
            product_id: prod.id,
            qty_done: 1,
            location_id: this.state.activeLocationId || this.state.picking.location_id,
        });
        const created = this.state.lines.find((l) => l.product_id === prod.id);
        if (created) {
            this.state.selectedLineId = created.id;
        }
        this.notifySuccess();
    }

    _findLineWithRemainingDemand(productId) {
        return this.state.lines.find(
            (l) =>
                l.product_id === productId &&
                (!this.state.activeLocationId || l.location_id === this.state.activeLocationId) &&
                (l.demand || 0) > (l.qty_done || 0)
        );
    }

    _findAbsorbingLine(productId) {
        return this.state.lines.find(
            (l) =>
                l.product_id === productId &&
                (!this.state.activeLocationId || l.location_id === this.state.activeLocationId) &&
                ((l.demand || 0) > (l.qty_done || 0) || (l.demand || 0) === 0)
        );
    }

    _hasReservations() {
        return this.state.lines.some(
            (l) => (l.demand || 0) > 0 && (l.demand || 0) > (l.qty_done || 0)
        );
    }

    _askBeforeNewLinesCreation(prod) {
        if (!this._hasReservations() && this.state.lines.length === 0) {
            return false;
        }
        // One predicate: true when the scanned product has no line on the operation
        // that is still incomplete or still has demand (a new product or a fully
        // picked line); an extra line on this receipt absorbs further scans.
        return !this.state.lines.some(
            (l) =>
                l.product_id === prod.id &&
                ((l.demand || 0) > (l.qty_done || 0) || (l.demand || 0) === 0)
        );
    }

    _addInConfirmationQueue(prod) {
        const existingExtra = this.state.extraProductsDialog.find((e) => e.product_id === prod.id);
        if (existingExtra) {
            existingExtra.qty += 1;
        } else {
            this.state.extraProductsDialog.push({
                product_id: prod.id,
                product_name: prod.name,
                qty: 1,
                checked: true,
                faulty: true,
            });
        }
        playBarcodeSound("notice", this.state.config.mute_sound);
    }

    _suggestToBatch(prod) {
        const picking = this.state.picking || {};
        const batchable = picking.batchable_product_ids || [];
        if (!batchable.includes(prod.id)) {
            return false;
        }
        const candidates = (picking.candidate_pickings || []).filter((p) => p.id !== this.resId);
        if (!candidates.length) {
            return false;
        }
        // Keep the scanned quantity in the extra-product queue so Add Product adds it.
        const existingExtra = this.state.extraProductsDialog.find((e) => e.product_id === prod.id);
        if (existingExtra) {
            existingExtra.qty += 1;
        } else {
            this.state.extraProductsDialog.push({
                product_id: prod.id,
                product_name: prod.name,
                qty: 1,
                checked: true,
                faulty: true,
            });
        }
        this.state.batchSuggestionDialog = {
            product_id: prod.id,
            product_name: prod.name,
            candidates,
        };
        playBarcodeSound("notice", this.state.config.mute_sound);
        return true;
    }

    async confirmBatchSuggestion() {
        const dlg = this.state.batchSuggestionDialog;
        if (!dlg) {
            return;
        }
        const extra = this.state.extraProductsDialog.find((e) => e.product_id === dlg.product_id);
        const qty = extra ? extra.qty : 1;
        this.state.batchSuggestionDialog = null;
        this.state.extraProductsDialog = this.state.extraProductsDialog.filter(
            (e) => e.product_id !== dlg.product_id
        );
        try {
            const action = await this.orm.call(
                "stock.picking",
                "action_batch_pickings_from_barcode",
                [[this.resId]],
                { product_id: dlg.product_id, quantity: qty }
            );
            if (action && action.type) {
                await this.action.doAction(action);
            }
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Unable to batch receipts.");
        }
    }

    async chooseAddProductFromSuggestion() {
        const dlg = this.state.batchSuggestionDialog;
        this.state.batchSuggestionDialog = null;
        if (!dlg) {
            return;
        }
        // Apply the extra product(s) queued for confirmation to the current receipt.
        await this.confirmExtraProducts();
    }

    dismissBatchSuggestion() {
        const dlg = this.state.batchSuggestionDialog;
        this.state.batchSuggestionDialog = null;
        if (!dlg) {
            return;
        }
        this.state.extraProductsDialog = this.state.extraProductsDialog.filter(
            (e) => e.product_id !== dlg.product_id
        );
    }

    async handleLotScan(lotName, productId) {
        if (this.isInventory) {
            const match = this.state.lines.find((l) => l.lot_name === lotName);
            if (match) {
                const nextQty = match.inventory_quantity_set ? match.counted_qty + 1 : 1;
                await this.saveBarcodeData("stock.quant", false, [
                    { id: match.id, inventory_quantity: nextQty, inventory_quantity_set: true },
                ]);
                this.state.selectedLineId = match.id;
                this.notifySuccess();
            } else {
                this.notifyError(`Lot ${lotName} was not found in due inventory counts.`);
            }
            return;
        }
        // Check duplicate serial on transfer (R7)
        const dup = this.state.lines.find(
            (l) => l.product_tracking === "serial" && l.lot_name === lotName && l.qty_done > 0
        );
        if (dup) {
            this.notifyError(`Serial number ${lotName} has already been scanned.`);
            return;
        }
        const target =
            (this.selectedLine && (!productId || this.selectedLine.product_id === productId) && this.selectedLine) ||
            this.state.lines.find((l) => l.product_id === productId && !l.lot_name) ||
            this.state.lines.find((l) => l.product_id === productId);
        if (!target) {
            this.notifyError(`No matching tracked line found for lot ${lotName}.`);
            return;
        }
        const nextQty = target.product_tracking === "serial" ? 1 : Math.max(1, target.qty_done || 1);
        await this.saveBarcodeData("stock.picking", this.resId, {
            line_id: target.id,
            product_id: target.product_id,
            lot_name: lotName,
            qty_done: nextQty,
        });
        this.state.selectedLineId = target.id;
        this.notifySuccess();
    }

    // ------------------------------------------------------------------
    // Line Card Quick Controls
    // ------------------------------------------------------------------

    selectLine(line) {
        if (this.isLineLocked(line)) {
            return;
        }
        this.state.selectedLineId = line.id;
    }

    async adjustTransferLine(line, delta) {
        if (this.isLineLocked(line)) {
            return;
        }
        const nextQty = Math.max(0, (line.qty_done || 0) + delta);
        await this.saveBarcodeData(this.modelName, this.resId, {
            line_id: line.id,
            picking_id: line.picking_id || false,
            qty_done: nextQty,
        });
        this.state.selectedLineId = line.id;
    }

    async fulfillTransferLine(line) {
        if (this.isLineLocked(line)) {
            return;
        }
        await this.saveBarcodeData(this.modelName, this.resId, {
            line_id: line.id,
            picking_id: line.picking_id || false,
            qty_done: line.demand,
        });
        this.state.selectedLineId = line.id;
    }

    async deleteTransferLine(line) {
        const targetId = this.isBatch ? line.picking_id : this.resId;
        if (this.isBatch) {
            await this.callSave("stock.picking", "cb_delete_line", [[targetId], line.id]);
            await this.reloadData();
        } else {
            await this.callSave("stock.picking", "cb_delete_line", [[targetId], line.id]);
        }
        if (this.state.selectedLineId === line.id) {
            this.state.selectedLineId = null;
        }
    }

    async adjustInventoryLine(line, delta) {
        const cur = line.inventory_quantity_set ? Number(line.counted_qty || 0) : 0;
        const nextQty = Math.max(0, cur + delta);
        await this.saveBarcodeData("stock.quant", false, [
            { id: line.id, inventory_quantity: nextQty, inventory_quantity_set: true },
        ]);
        this.state.selectedLineId = line.id;
    }

    async fulfillInventoryLine(line) {
        await this.saveBarcodeData("stock.quant", false, [
            { id: line.id, inventory_quantity: line.expected_qty, inventory_quantity_set: true },
        ]);
        this.state.selectedLineId = line.id;
    }

    async setInventoryZero(line) {
        await this.saveBarcodeData("stock.quant", false, [
            { id: line.id, inventory_quantity: 0, inventory_quantity_set: true },
        ]);
        this.state.selectedLineId = line.id;
    }

    async unsetInventoryLine(line) {
        await this.saveBarcodeData("stock.quant", false, [
            { id: line.id, inventory_quantity: 0, inventory_quantity_set: false },
        ]);
        this.state.selectedLineId = line.id;
    }

    async removeInventoryLine(line) {
        await this.orm.call("stock.quant", "action_remove_quant_in_barcode", [[line.id]]);
        await this.reloadData();
    }

    // ------------------------------------------------------------------
    // Line Edit Form & Digipad (S5)
    // ------------------------------------------------------------------

    buildEditFormFromLine(line) {
        return {
            isNew: false,
            line_id: line.id,
            picking_id: line.picking_id || false,
            product_id: line.product_id,
            product_name: line.product_name,
            product_code: line.product_code,
            formatted_product_barcode: line.formatted_product_barcode,
            product_tracking: line.product_tracking,
            has_image: line.has_image,
            image_url: line.image_url,
            image_full_url: line.image_full_url,
            qty_done: this.isInventory
                ? (line.inventory_quantity_set ? line.counted_qty : line.expected_qty)
                : line.qty_done,
            demand: line.demand || 0,
            expected_qty: line.expected_qty || 0,
            uom_id: line.uom_id,
            location_id: line.location_id,
            location_dest_id: line.location_dest_id || this.state.picking.location_dest_id,
            package_id: line.package_id || false,
            result_package_id: line.result_package_id || false,
            outermost_result_package_id: line.outermost_result_package_id || false,
            owner_id: line.owner_id || false,
            lot_id: line.lot_id || false,
            lot_name: line.lot_name || "",
            hide_lot_name: Boolean(line.hide_lot_name),
            can_delete: Boolean(line.can_delete),
        };
    }

    buildNewEditForm(defaultLoc) {
        return {
            isNew: true,
            line_id: false,
            picking_id: false,
            product_id: false,
            product_name: "",
            product_code: "",
            formatted_product_barcode: "No Barcode",
            product_tracking: "none",
            has_image: false,
            image_url: "",
            image_full_url: "",
            qty_done: 1,
            demand: 1,
            expected_qty: 0,
            uom_id: this.state.uoms[0] ? this.state.uoms[0].id : false,
            location_id: defaultLoc,
            location_dest_id: this.state.picking.location_dest_id || defaultLoc,
            package_id: false,
            result_package_id: false,
            outermost_result_package_id: false,
            owner_id: false,
            lot_id: false,
            lot_name: "",
            hide_lot_name: false,
            can_delete: false,
        };
    }

    buildSaveLineVals(f) {
        return {
            line_id: f.isNew ? false : f.line_id,
            picking_id: f.picking_id || false,
            product_id: f.product_id,
            qty_done: Number(f.qty_done || 0),
            uom_id: f.uom_id,
            location_id: f.location_id,
            location_dest_id: f.location_dest_id,
            package_id: f.package_id || false,
            result_package_id: f.result_package_id || false,
            outermost_result_package_id: f.outermost_result_package_id || false,
            owner_id: f.owner_id || false,
            lot_id: f.lot_id || false,
            lot_name: f.lot_name,
        };
    }

    async openEditLine(line) {
        if (this.isLineLocked(line)) {
            return;
        }
        this.state.editForm = this.buildEditFormFromLine(line);
        this.state.editQuants = [];
        this.state.editPackagings = [];
        this.state.viewMode = "edit_line";
        if (!this.isInventory && line.product_id) {
            const pickId = this.isBatch ? line.picking_id : this.resId;
            if (pickId && !this.isManufacturing) {
                const ctx = await this.orm.call("stock.picking", "cb_get_line_edit_context", [
                    pickId,
                    line.product_id,
                    line.location_id,
                ]);
                this.state.editQuants = (ctx && ctx.quants) || [];
                this.state.editPackagings = (ctx && ctx.packaging_uoms) || [];
            }
        }
    }

    async openAddLine() {
        const defaultLoc =
            this.state.activeLocationId ||
            (this.isInventory
                ? (this.state.locations[0] && this.state.locations[0].id)
                : this.state.picking.location_id);
        this.state.editForm = this.buildNewEditForm(defaultLoc);
        this.state.productQuery = "";
        this.state.editQuants = [];
        this.state.editPackagings = [];
        this.state.productResults = await this.searchEditableProducts("");
        this.state.viewMode = "edit_line";
    }

    async searchEditableProducts(query) {
        return await this.orm.call("stock.picking", "cb_search_products", [query]);
    }

    async onProductSearchInput(ev) {
        this.state.productQuery = ev.target.value;
        this.state.productResults = await this.searchEditableProducts(this.state.productQuery);
    }

    onPickEditProduct(_prod) {}

    async pickEditProduct(prod) {
        this.state.editForm.product_id = prod.id;
        this.state.editForm.product_name = prod.name;
        this.state.editForm.product_code = prod.default_code;
        this.state.editForm.formatted_product_barcode = prod.barcode ? `[${prod.barcode}]` : "No Barcode";
        this.state.editForm.product_tracking = prod.tracking;
        this.state.editForm.uom_id = prod.uom_id;
        this.state.editForm.has_image = prod.has_image;
        this.state.editForm.image_url = prod.image_url;
        this.state.productQuery = prod.name;
        this.onPickEditProduct(prod);
        if (!this.isInventory && !this.isManufacturing && this.resId) {
            const pickId = this.isBatch ? (this.state.lines[0] && this.state.lines[0].picking_id) : this.resId;
            if (pickId) {
                const ctx = await this.orm.call("stock.picking", "cb_get_line_edit_context", [
                    pickId,
                    prod.id,
                ]);
                this.state.editQuants = (ctx && ctx.quants) || [];
                this.state.editPackagings = (ctx && ctx.packaging_uoms) || [];
            }
        }
    }

    onEditQtyInput(ev) {
        const val = parseFloat(ev.target.value);
        this.state.editForm.qty_done = Number.isFinite(val) && val >= 0 ? val : 0;
    }

    onEditFieldUpdated(_field, _value) {}

    onEditFieldChange(field, value) {
        this.state.editForm[field] = value;
        if (field === "lot_name") {
            this.state.editForm.lot_id = false;
        }
        this.onEditFieldUpdated(field, value);
    }

    digipadSetZero() {
        this.state.editForm.qty_done = 0;
    }

    digipadDelta(delta) {
        const next = Math.max(0, Number(this.state.editForm.qty_done || 0) + delta);
        this.state.editForm.qty_done = Math.round(next * 10000) / 10000;
    }

    digipadFulfill() {
        const target = this.isInventory
            ? Number(this.state.editForm.expected_qty || 0)
            : Number(this.state.editForm.demand || 0);
        this.state.editForm.qty_done = target;
    }

    applyStockQuantCard(q) {
        this.state.editForm.location_id = q.location_id;
        if (q.lot_name) {
            this.state.editForm.lot_name = q.lot_name;
        }
        if (q.package_id) {
            this.state.editForm.package_id = q.package_id;
        }
        if (q.owner_id) {
            this.state.editForm.owner_id = q.owner_id;
        }
    }

    async saveEditLine() {
        const f = this.state.editForm;
        if (!f || !f.product_id) {
            this.notifyError("Choose a product before confirming.");
            return;
        }
        if (this.isInventory) {
            await this.saveBarcodeData("stock.quant", false, [
                {
                    id: f.isNew ? false : f.line_id,
                    product_id: f.product_id,
                    location_id: f.location_id,
                    lot_name: f.lot_name,
                    package_id: f.package_id || false,
                    owner_id: f.owner_id || false,
                    inventory_quantity: Number(f.qty_done || 0),
                    inventory_quantity_set: true,
                },
            ]);
        } else {
            await this.saveBarcodeData(this.modelName, this.resId, this.buildSaveLineVals(f));
        }
        this.closeSubView();
    }

    async deleteEditingLine() {
        if (!this.state.editForm || this.state.editForm.isNew) {
            return;
        }
        const targetId = this.isBatch ? this.state.editForm.picking_id : this.resId;
        await this.callSave("stock.picking", "cb_delete_line", [
            [targetId],
            this.state.editForm.line_id,
        ]);
        if (this.isBatch) {
            await this.reloadData();
        }
        this.closeSubView();
    }

    // ------------------------------------------------------------------
    // Footer Actions: Put In Pack, Validate, Backorder, Inventory Confirm
    // ------------------------------------------------------------------

    _hasPackableLine() {
        if (this.isManufacturing) {
            return true;
        }
        return this.state.lines.some((ln) => (ln.qty_done || 0) > 0 && !ln.result_package_id);
    }

    async putInPack() {
        const fromActionsSheet = this.state.viewMode === "actions";
        if (!this._hasPackableLine()) {
            // R39: packing an empty/tracked-unlot line must not crash; ignore any
            // non-object result and return the operator to the menu on sheet close.
            if (fromActionsSheet) {
                this.state.viewMode = "lines";
                await this.action.doAction("stock_barcode.stock_barcode_action_main_menu");
            }
            return;
        }
        try {
            const result = await this.callSave(this.modelName, "cb_put_in_pack", [[this.resId]]);
            if (result && typeof result === "object") {
                this.notifySuccess();
            }
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Unable to pack items.");
        }
    }

    _shouldRefreshData(res) {
        return Boolean(res && res.status === "done" && this.state.picking && this.state.picking.state === "draft");
    }

    async validateTransfer() {
        try {
            const res = await this.orm.call(this.modelName, "cb_validate_transfer", [[this.resId]]);
            if (this._shouldRefreshData(res)) {
                await this.reloadData();
            }
            if (res && res.status === "kit_exploded") {
                this.applyPayload(res.data);
                this.notifyError(
                    res.message ||
                        "Kit items were expanded into their components. Review the updated lines before validating."
                );
                return;
            }
            if (res && res.status === "action" && res.action) {
                if (res.data) {
                    this.applyPayload(res.data);
                }
                await this.action.doAction(res.action, {
                    onClose: async () => {
                        await this.onActionWizardClosed();
                    },
                });
                return;
            }
            if (res && res.status === "backorder_required") {
                this.state.backorderDialog = {
                    policy: res.policy || "ask",
                    lines: res.incomplete_lines || [],
                };
                return;
            }
            const wasDraft = this.state.picking && this.state.picking.state === "draft";
            if (wasDraft) {
                await this.reloadData();
            }
            this.notifySuccess("Transfer validated.");
            const isDone = this.state.picking && this.state.picking.state === "done";
            if (isDone || !wasDraft) {
                await this.onBack();
            }
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Validation failed.");
            if (this.state.picking.state === "draft" || this.state.picking.quality_check_todo) {
                await this.reloadData();
            }
        }
    }

    closeBackorderDialog() {
        this.state.backorderDialog = null;
    }

    async confirmBackorder(choice) {
        this.state.backorderDialog = null;
        try {
            const res = await this.orm.call("stock.picking", "cb_validate_transfer", [[this.resId]], {
                create_backorder: choice,
            });
            if (res && res.status === "action" && res.action) {
                if (res.data) {
                    this.applyPayload(res.data);
                }
                await this.action.doAction(res.action, {
                    onClose: async () => {
                        await this.onActionWizardClosed();
                    },
                });
                return;
            }
            if (this.state.picking && this.state.picking.state === "draft") {
                await this.reloadData();
            }
            this.notifySuccess("Transfer validated.");
            await this.onBack();
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Validation failed.");
        }
    }

    async openInventoryConfirm() {
        const setIds = this.state.lines.filter((l) => l.inventory_quantity_set).map((l) => l.id);
        if (!setIds.length) {
            this.notifyError("Count at least one item before confirming.");
            return;
        }
        const siblings = await this.orm.call("stock.quant", "cb_check_uncounted_siblings", [setIds]);
        if (siblings && siblings.length) {
            this.state.siblingWarningDialog = { siblings };
            return;
        }
        this.state.zeroUncountedSiblings = false;
        this.state.inventoryConfirmOpen = true;
    }

    closeSiblingWarning() {
        this.state.siblingWarningDialog = null;
    }

    proceedFromSiblingWarning(zeroSiblings) {
        this.state.zeroUncountedSiblings = Boolean(zeroSiblings);
        this.state.siblingWarningDialog = null;
        this.state.inventoryConfirmOpen = true;
    }

    closeInventoryConfirm() {
        this.state.inventoryConfirmOpen = false;
    }

    onInventoryReasonInput(ev) {
        this.state.inventoryReason = ev.target.value;
    }

    async applyInventoryNow() {
        const setIds = this.state.lines.filter((l) => l.inventory_quantity_set).map((l) => l.id);
        if (!setIds.length) {
            this.notifyError("Count at least one item before applying.");
            return;
        }
        await this.orm.call("stock.quant", "action_validate", [setIds], {
            inventory_name: this.state.inventoryReason || "Physical Inventory",
            zero_uncounted_siblings: this.state.zeroUncountedSiblings,
        });
        this.state.inventoryConfirmOpen = false;
        this.notifySuccess("Inventory adjustment applied.");
        await this.action.doAction("stock_barcode.stock_barcode_action_main_menu");
    }

    async waitInventoryReview() {
        this.state.inventoryConfirmOpen = false;
        this.notifySuccess("Counts saved for review.");
        await this.action.doAction("stock_barcode.stock_barcode_action_main_menu");
    }

    // ------------------------------------------------------------------
    // Actions Menu, Reports, Scrap, Cancel, Return, Extra Products, Lots, Image
    // ------------------------------------------------------------------

    toggleCountEntireLocations() {
        this.state.countEntireLocations = !this.state.countEntireLocations;
    }

    async printReport(xmlId) {
        if (this.isInventory) {
            const setIds = this.state.lines.filter((l) => l.inventory_quantity_set).map((l) => l.id);
            if (!setIds.length) {
                this.notifyError("There are no counted lines to print.");
                return;
            }
            await this.action.doAction(xmlId, { additionalContext: { active_ids: setIds } });
            return;
        }
        await this.action.doAction(xmlId, { additionalContext: { active_ids: [this.resId] } });
    }

    async openLabelWizard() {
        if (this.isBatch) {
            const result = await this.orm.call("stock.picking.batch", "cb_open_batch_label_wizard", [
                [this.resId],
            ]);
            if (result && result.type) {
                await this.action.doAction(result);
            }
            return;
        }
        const result = await this.orm.call("stock.picking", "action_open_label_type", [[this.resId]]);
        if (result && result.type) {
            await this.action.doAction(result);
        }
    }

    async openAllocationReport() {
        await this.action.doAction("stock.stock_reception_action", {
            additionalContext: { default_picking_ids: [this.resId] },
        });
    }

    get scrapSourceLocationId() {
        if (this.isManufacturing && this.state.picking) {
            return this.state.picking.scrap_context
                ? this.state.picking.scrap_context.default_location_id || false
                : false;
        }
        if (this.isBatch) {
            const ctx = this.state.picking.scrap_context || {};
            if (this.state.picking.state === "done" && this.selectedLine && this.selectedLine.location_dest_id) {
                return this.selectedLine.location_dest_id;
            }
            return ctx.default_location_id || false;
        }
        const ctx = (this.state.picking && this.state.picking.scrap_context) || {};
        if (ctx.default_location_id) {
            return ctx.default_location_id;
        }
        return this.state.picking && this.state.picking.state === "done"
            ? this.state.picking.location_dest_id
            : this.state.picking.location_id;
    }

    openScrapView() {
        const firstProd = this.scrapProductOptions[0] ? this.scrapProductOptions[0].id : "";
        const ctx = (this.state.picking && this.state.picking.scrap_context) || {};
        this.state.scrapForm = {
            product_id: firstProd,
            quantity: ctx.default_quantity || 1,
            location_id: this.scrapSourceLocationId,
            location_dest_id: ctx.default_location_dest_id || false,
        };
        this.state.viewMode = "scrap";
    }

    onScrapFieldChange(field, val) {
        this.state.scrapForm[field] = val;
    }

    async confirmScrap() {
        try {
            const targetPickId = this.isBatch
                ? this.state.lines[0] && this.state.lines[0].picking_id
                : this.resId;
            if (!targetPickId) {
                this.notifyError("No transfer is available to scrap from.");
                return;
            }
            const res = await this.orm.call("stock.picking", "cb_scrap_product", [
                [targetPickId],
                this.state.scrapForm.product_id,
                this.state.scrapForm.quantity,
                this.state.scrapForm.location_id || false,
            ]);
            if (this.isBatch) {
                await this.reloadData();
            } else {
                this.applyPayload(res);
            }
            this.notifySuccess("Product scrapped.");
            this.closeSubView();
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Scrap failed.");
        }
    }

    async openCancelDialog() {
        const act = await this.orm.call(this.modelName, "action_cancel_from_barcode", [[this.resId]]);
        await this.action.doAction(act, {
            onClose: async (infos) => {
                if (infos && infos.cancelled) {
                    await this.onBack();
                } else {
                    await this.reloadData();
                }
            },
        });
    }

    async createReturnTransfer() {
        const result = await this.orm.call("stock.picking", "action_create_return_picking", [[this.resId]]);
        if (result && result.type) {
            await this.action.doAction(result);
        }
    }

    toggleExtraProduct(productId) {
        const item = this.state.extraProductsDialog.find((e) => e.product_id === productId);
        if (item) {
            item.checked = !item.checked;
        }
    }

    discardExtraProducts() {
        this.state.extraProductsDialog = [];
    }

    async confirmExtraProducts() {
        const chosen = this.state.extraProductsDialog.filter((e) => e.checked);
        const productIds = chosen.map((e) => e.product_id);
        this.state.extraProductsDialog = [];
        for (const item of chosen) {
            await this.saveBarcodeData("stock.picking", this.resId, {
                product_id: item.product_id,
                qty_done: item.qty,
                location_id: this.state.activeLocationId || this.state.picking.location_id,
            });
        }
        const added = this.state.lines.find(
            (l) => productIds.includes(l.product_id) && (l.demand || 0) === 0 && l.qty_done > 0
        );
        if (added) {
            this.state.selectedLineId = added.id;
        }
        if (chosen.length) {
            this.notifySuccess();
        }
    }

    async openGenerateLotsModal(line) {
        const tracking = line.product_tracking === "serial" ? "serial" : "lot";
        const modal = {
            lineId: line.id,
            product_id: line.product_id,
            tracking,
            mode: "only_one",
            firstLot: line.lot_name || "",
            count: Math.max(1, Math.round(line.demand || 1)),
            quantity: Math.max(1, Math.round(line.demand || 1)),
            quantityPerLot: 1,
            isSmall: typeof window !== "undefined" && window.innerWidth < 768,
        };
        this.state.generateLotsModal = modal;
        if (!modal.firstLot && line.product_id) {
            try {
                const nextSerial = await this.orm.call(
                    "product.product",
                    "read",
                    [[line.product_id], ["next_serial"]],
                    { context: { complete_next_serial: true } }
                );
                if (nextSerial && nextSerial[0] && nextSerial[0].next_serial) {
                    if (this.state.generateLotsModal === modal) {
                        modal.firstLot = nextSerial[0].next_serial;
                    }
                }
            } catch {
                // Keep the empty default when the next serial cannot be read.
            }
        }
    }

    onGenLotInput(field, val) {
        this.state.generateLotsModal[field] = val;
    }

    closeGenerateLotsModal() {
        this.state.generateLotsModal = null;
    }

    get genLotModeOptions() {
        return [
            { value: "only_one", label: "Only One" },
            { value: "all", label: "All" },
        ];
    }

    get genLotTrackingLabel() {
        const m = this.state.generateLotsModal;
        if (!m) {
            return "Lot Number";
        }
        const isSerial = m.tracking === "serial";
        const single = m.mode !== "all";
        if (isSerial) {
            return single ? "Serial Number" : "First Serial Number";
        }
        return single ? "Lot Number" : "First Lot Number";
    }

    get genLotCountLabel() {
        const m = this.state.generateLotsModal;
        if (!m) {
            return "Quantity";
        }
        if (m.tracking === "serial") {
            return m.mode === "all" ? "Number of serial numbers" : "Quantity";
        }
        return m.mode === "all" ? "Quantity received" : "Quantity";
    }

    get genLotMode() {
        return this.state.generateLotsModal ? this.state.generateLotsModal.mode : "only_one";
    }

    async confirmGenerateLots() {
        const m = this.state.generateLotsModal;
        if (!m || !m.firstLot) {
            this.notifyError("Enter a starting lot or serial number.");
            return;
        }
        const count = m.mode === "all" ? Math.max(1, Number(m.count || m.quantity || 1)) : 1;
        const res = await this.orm.call("stock.picking", "cb_generate_lots", [
            [this.resId],
            m.lineId,
            m.firstLot,
            count,
        ]);
        this.applyPayload(res);
        this.state.generateLotsModal = null;
        this.notifySuccess();
    }

    openImageModal(line) {
        this.state.imageModal = {
            name: line.product_name,
            url: line.image_full_url || line.image_url,
        };
    }

    closeImageModal() {
        this.state.imageModal = null;
    }
}

registry.category("actions").add("stock_barcode_client_action", StockBarcodeClientAction);
