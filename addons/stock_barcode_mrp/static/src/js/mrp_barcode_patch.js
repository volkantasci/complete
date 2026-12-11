// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";
import { HeaderComponent } from "./mrp_header_component";

StockBarcodeClientAction.components = {
    ...(StockBarcodeClientAction.components || {}),
    HeaderComponent,
};

patch(StockBarcodeClientAction.prototype, {
    applyPayload(res) {
        super.applyPayload(res);
        if (res && res.data && res.data.views) {
            this.moFormViewId = res.data.views.mrp_barcode_form || false;
        }
    },

    get activeLines() {
        if (this.isManufacturing && this.isInByProductsMode) {
            return this.state.byproductLines || [];
        }
        return super.activeLines;
    },

    get groupByDestination() {
        if (this.isManufacturing && this.isInByProductsMode) {
            return true;
        }
        return super.groupByDestination;
    },

    get addLineButtonLabel() {
        if (this.isManufacturing) {
            if (!this.resId) {
                return "Add Product";
            }
            return this.isInByProductsMode ? "Add By-Product" : "Add Component";
        }
        return super.addLineButtonLabel;
    },

    get validateButtonLabel() {
        if (this.isManufacturing) {
            return "Produce";
        }
        return super.validateButtonLabel;
    },

    get displayRegisterByProductButton() {
        return Boolean(
            this.isManufacturing &&
                this.resId &&
                !this.isInByProductsMode &&
                !this.isClosedTransfer &&
                this.state.groups &&
                this.state.groups.group_mrp_byproducts
        );
    },

    get isMoHeaderComplete() {
        const ord = this.state.picking || {};
        if (!ord.product_qty || Number(ord.qty_producing || 0) < Number(ord.product_qty)) {
            return false;
        }
        const tracked = ord.product_tracking === "lot" || ord.product_tracking === "serial";
        if (tracked && !(ord.lot_producing_ids || []).length) {
            return false;
        }
        return true;
    },

    get isValidateDisabled() {
        if (this.isManufacturing) {
            const ord = this.state.picking || {};
            if (!["confirmed", "progress", "to_close"].includes(ord.state)) {
                return true;
            }
            if (Number(ord.qty_producing || 0) <= 0 && !this.state.config.barcode_validation_full) {
                return true;
            }
            return false;
        }
        return super.isValidateDisabled;
    },

    get highlightValidateButton() {
        if (this.isManufacturing) {
            if (this.state.picking && this.state.picking.quality_check_todo) {
                return false;
            }
            return this.isMoHeaderComplete && !this.isValidateDisabled;
        }
        return super.highlightValidateButton;
    },

    get isPutInPackDisabled() {
        if (this.isManufacturing && this.isInByProductsMode) {
            return !(this.state.byproductLines || []).some(
                (ln) => ln.qty_done > 0 && !ln.result_package_id
            );
        }
        return super.isPutInPackDisabled;
    },

    get showDestinationLocationOnLine() {
        if (this.isManufacturing) {
            return Boolean(this.isInByProductsMode && this.state.groups.group_stock_multi_locations);
        }
        return super.showDestinationLocationOnLine;
    },

    get showSourceLocationInEdit() {
        if (this.isManufacturing) {
            const isByp = Boolean(this.state.editForm && this.state.editForm.is_byproduct);
            return Boolean(!isByp && this.state.groups.group_stock_multi_locations);
        }
        return super.showSourceLocationInEdit;
    },

    get showDestLocationInEdit() {
        if (this.isManufacturing) {
            const isByp = Boolean(this.state.editForm && this.state.editForm.is_byproduct);
            return Boolean(isByp && this.state.groups.group_stock_multi_locations);
        }
        return super.showDestLocationInEdit;
    },

    get showSourcePackageInEdit() {
        if (this.isManufacturing) {
            return false;
        }
        return super.showSourcePackageInEdit;
    },

    get showDestPackageInEdit() {
        if (this.isManufacturing) {
            const isByp = Boolean(this.state.editForm && this.state.editForm.is_byproduct);
            return Boolean(isByp && this.state.groups.group_tracking_lot);
        }
        return super.showDestPackageInEdit;
    },

    get showContainerPackageInEdit() {
        if (this.isManufacturing) {
            return false;
        }
        return super.showContainerPackageInEdit;
    },

    get scanPromptText() {
        if (this.isManufacturing) {
            if (!this.resId) {
                return "Scan a finished product or tap Add Product";
            }
            const ord = this.state.picking || {};
            if (this.isMoHeaderComplete) {
                return "Press 'Produce' or scan another component";
            }
            const anyConsumed =
                Number(ord.qty_producing || 0) > 0 || this.state.lines.some((l) => l.qty_done > 0);
            return anyConsumed ? "Scan your final product or more components" : "Scan a component";
        }
        return super.scanPromptText;
    },

    get scanPromptIcon() {
        if (this.isManufacturing && this.isMoHeaderComplete) {
            return "check_circle";
        }
        return super.scanPromptIcon;
    },

    get extraCommandMap() {
        return {
            ...super.extraCommandMap,
            OCDDISC: "discard_subview",
            OBTPRMO: "print_production_order",
            OBTPRPL: "print_finished_label_pdf",
        };
    },

    lineGroupInfo(line) {
        const info = super.lineGroupInfo(line);
        if (!this.isManufacturing && line.is_kit_component && line.bom_line_id) {
            return { ...info, groupKey: `${info.groupKey}_bom_${line.bom_line_id}` };
        }
        return info;
    },

    canGenerateLots(line) {
        if (this.isManufacturing) {
            return false;
        }
        return super.canGenerateLots(line);
    },

    async onBack() {
        if (this.isManufacturing && this.state.viewMode === "lines" && this.state.inByProductsMode) {
            this.state.inByProductsMode = false;
            return;
        }
        await super.onBack();
    },

    closeSubView() {
        this.state.moHeaderForm = null;
        super.closeSubView();
    },

    openTransferDetails() {
        if (this.isManufacturing) {
            if (!this.resId) {
                return;
            }
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "mrp.production",
                res_id: this.resId,
                views: [[this.moFormViewId || false, "form"]],
                target: "current",
            });
            return;
        }
        super.openTransferDetails();
    },

    enterByProductsMode() {
        this.state.inByProductsMode = true;
    },

    async executeCommand(cmd) {
        if (cmd === "discard_subview") {
            await this.onBack();
            return;
        }
        if (cmd === "print_production_order" && this.isManufacturing) {
            await this.printReport("mrp.action_report_production_order");
            return;
        }
        if (cmd === "print_finished_label_pdf" && this.isManufacturing) {
            await this.printMoFinishedLabel("pdf");
            return;
        }
        await super.executeCommand(cmd);
    },

    async generateMoFinishedLot() {
        if (!this.resId) {
            return;
        }
        try {
            const payload = await this.orm.call("mrp.production", "set_lot_producing", [
                [this.resId],
            ]);
            this.applyPayload(payload);
            this.notifySuccess();
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) || "Unable to generate tracking number."
            );
        }
    },

    async produceMoRemaining() {
        if (!this.resId) {
            return;
        }
        const target = Number(this.state.picking.product_qty || 0);
        try {
            const out = await this.orm.call(
                "mrp.production",
                "barcode_update_qty_producing",
                [[this.resId], target]
            );
            if (out && out.payload) {
                this.applyPayload(out.payload);
            }
            this.notifySuccess();
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) || "Unable to update produced quantity."
            );
        }
    },

    async generateByProductLot(line) {
        if (!this.resId || !line) {
            return;
        }
        try {
            const payload = await this.orm.call(
                "mrp.production",
                "action_generate_byproduct_lot",
                [[this.resId], line.id]
            );
            this.applyPayload(payload);
            this.notifySuccess();
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) || "Unable to generate by-product lot."
            );
        }
    },

    async openMoHeaderEdit() {
        const ord = this.state.picking || {};
        this.state.moHeaderForm = {
            product_id: ord.product_id || false,
            product_code: ord.product_code || "",
            product_name: ord.product_name || "",
            product_tracking: ord.product_tracking || "none",
            product_qty: Number(ord.product_qty || 1),
            qty_producing: Number(ord.qty_producing || 0),
            uom_id: ord.uom_id || false,
            uom_name: ord.uom_name || "",
            location_dest_name: ord.location_dest_name || "",
            lot_names: (ord.lot_producing_ids || []).map((l) => l.name),
            addingLot: false,
            draftLot: "",
        };
        if (!this.resId) {
            this.state.productQuery = "";
            this.state.productResults = await this.orm.call(
                "mrp.production",
                "cb_search_mo_products",
                [],
                {
                    exclude_finished: false,
                    company_id: ord.company_id || false,
                }
            );
        }
        this.state.viewMode = "edit_mo_header";
    },

    async onMoFinishedSearchInput(ev) {
        this.state.productQuery = ev.target.value;
        this.state.productResults = await this.orm.call(
            "mrp.production",
            "cb_search_mo_products",
            [],
            {
                query: this.state.productQuery,
                exclude_finished: false,
                company_id: (this.state.picking && this.state.picking.company_id) || false,
            }
        );
    },

    pickMoFinishedProduct(prod) {
        const hf = this.state.moHeaderForm;
        if (!hf) {
            return;
        }
        hf.product_id = prod.id;
        hf.product_code = prod.default_code;
        hf.product_name = prod.name;
        hf.product_tracking = prod.tracking;
        hf.uom_id = prod.uom_id;
        hf.uom_name = prod.uom_name;
        this.state.productQuery = prod.name;
    },

    onMoHeaderQtyInput(ev) {
        const val = parseFloat(ev.target.value);
        const safe = Number.isFinite(val) && val >= 0 ? val : 0;
        if (this.resId) {
            this.state.moHeaderForm.qty_producing = safe;
        } else {
            this.state.moHeaderForm.product_qty = safe;
        }
    },

    setMoHeaderQty(val) {
        this.state.moHeaderForm.qty_producing = Math.max(0, Number(val || 0));
    },

    stepMoHeaderQty(delta) {
        const cur = Number(this.state.moHeaderForm.qty_producing || 0);
        this.state.moHeaderForm.qty_producing = Math.max(0, Math.round((cur + delta) * 10000) / 10000);
    },

    startMoDraftLot() {
        this.state.moHeaderForm.addingLot = true;
        this.state.moHeaderForm.draftLot = "";
    },

    onMoDraftLotInput(ev) {
        this.state.moHeaderForm.draftLot = ev.target.value;
    },

    commitMoDraftLot() {
        const hf = this.state.moHeaderForm;
        const label = (hf.draftLot || "").trim();
        if (!label) {
            return;
        }
        if (hf.product_tracking === "serial" && hf.lot_names.includes(label)) {
            this.notifyError(`Serial number ${label} is already assigned on this order.`);
            return;
        }
        if (hf.product_tracking === "lot") {
            hf.lot_names = [label];
        } else {
            hf.lot_names.push(label);
        }
        hf.draftLot = "";
        hf.addingLot = false;
    },

    removeMoHeaderLot(idx) {
        this.state.moHeaderForm.lot_names.splice(idx, 1);
    },

    async openChangeProductionQty() {
        if (!this.resId || !this.state.moHeaderForm) {
            return;
        }
        await this.orm.call("mrp.production", "cb_save_mo_header", [
            [this.resId],
            {
                qty_producing: this.state.moHeaderForm.qty_producing,
                lot_names: this.state.moHeaderForm.lot_names,
            },
        ]);
        await this.action.doAction("mrp.action_change_production_qty", {
            additionalContext: { default_mo_id: this.resId, active_id: this.resId },
            onClose: async () => {
                await this.reloadData();
                await this.openMoHeaderEdit();
            },
        });
    },

    async saveMoHeaderForm() {
        const hf = this.state.moHeaderForm;
        if (!hf) {
            return;
        }
        try {
            const targetIds = this.resId ? [this.resId] : [];
            const payload = await this.orm.call("mrp.production", "cb_save_mo_header", [
                targetIds,
                {
                    company_id: this.state.picking.company_id || false,
                    picking_type_id: this.state.picking.picking_type_id || false,
                    product_id: hf.product_id,
                    product_qty: hf.product_qty,
                    qty_producing: hf.qty_producing,
                    uom_id: hf.uom_id,
                    lot_names: hf.lot_names,
                },
            ]);
            this.applyPayload(payload);
            this.closeSubView();
        } catch (err) {
            this.notifyError(
                (err && err.data && err.data.message) || "Unable to save manufacturing order."
            );
        }
    },

    buildEditFormFromLine(line) {
        const form = super.buildEditFormFromLine(line);
        if (this.isManufacturing) {
            form.is_byproduct = Boolean(line.is_byproduct || this.isInByProductsMode);
        }
        return form;
    },

    buildNewEditForm(defaultLoc) {
        const form = super.buildNewEditForm(defaultLoc);
        if (this.isManufacturing) {
            form.is_byproduct = Boolean(this.isInByProductsMode);
        }
        return form;
    },

    buildSaveLineVals(form) {
        const vals = super.buildSaveLineVals(form);
        if (this.isManufacturing) {
            vals.is_byproduct = Boolean(form.is_byproduct || this.isInByProductsMode);
        }
        return vals;
    },

    async openEditLine(line) {
        await super.openEditLine(line);
        if (this.isManufacturing && this.resId && line.product_id && !line.is_byproduct) {
            const ctx = await this.orm.call("mrp.production", "cb_get_mo_line_edit_context", [
                [this.resId],
                line.product_id,
                line.location_id,
            ]);
            this.state.editQuants = (ctx && ctx.quants) || [];
        }
    },

    async openAddLine() {
        if (this.isManufacturing && !this.resId) {
            await this.openMoHeaderEdit();
            return;
        }
        await super.openAddLine();
    },

    async searchEditableProducts(query) {
        if (this.isManufacturing) {
            return await this.orm.call("mrp.production", "cb_search_mo_products", [], {
                order_id: this.resId || false,
                query: query || "",
                exclude_finished: Boolean(this.resId),
            });
        }
        return await super.searchEditableProducts(query);
    },

    async adjustTransferLine(line, delta) {
        if (this.isManufacturing) {
            const nextQty = Math.max(0, (line.qty_done || 0) + delta);
            const res = await rpc("/stock_barcode/save_barcode_data", {
                model: "mrp.production",
                res_id: this.resId,
                write_vals: {
                    line_id: line.id,
                    qty_done: nextQty,
                    is_byproduct: Boolean(line.is_byproduct || this.isInByProductsMode),
                },
            });
            this.applyPayload(res);
            this.state.selectedLineId = line.id;
            return;
        }
        await super.adjustTransferLine(line, delta);
    },

    async fulfillTransferLine(line) {
        if (this.isManufacturing) {
            const res = await rpc("/stock_barcode/save_barcode_data", {
                model: "mrp.production",
                res_id: this.resId,
                write_vals: {
                    line_id: line.id,
                    qty_done: line.demand,
                    is_byproduct: Boolean(line.is_byproduct || this.isInByProductsMode),
                },
            });
            this.applyPayload(res);
            this.state.selectedLineId = line.id;
            return;
        }
        await super.fulfillTransferLine(line);
    },

    async deleteTransferLine(line) {
        if (this.isManufacturing) {
            const payload = await this.orm.call("mrp.production", "cb_delete_mo_line", [
                [this.resId],
                line.id,
            ]);
            this.applyPayload(payload);
            return;
        }
        await super.deleteTransferLine(line);
    },

    async deleteEditingLine() {
        if (this.isManufacturing && this.state.editForm && !this.state.editForm.isNew) {
            const payload = await this.orm.call("mrp.production", "cb_delete_mo_line", [
                [this.resId],
                this.state.editForm.line_id,
            ]);
            this.applyPayload(payload);
            this.closeSubView();
            return;
        }
        await super.deleteEditingLine();
    },

    async handleProductScan(prod) {
        if (!this.isManufacturing) {
            await super.handleProductScan(prod);
            return;
        }
        if (!this.resId) {
            const payload = await rpc("/stock_barcode_mrp/save_barcode_data", {
                model_vals: [
                    [
                        "mrp.production",
                        0,
                        {
                            company_id: this.state.picking.company_id || false,
                            picking_type_id: this.state.picking.picking_type_id || false,
                            product_id: prod.id,
                            product_qty: 1,
                        },
                    ],
                ],
            });
            this.applyPayload(payload);
            this.notifySuccess();
            return;
        }
        if (prod.id === this.state.picking.product_id) {
            if (this.isInByProductsMode) {
                this.notifyError(
                    "The order's finished product cannot be recorded as a by-product."
                );
                return;
            }
            const nextQty = Number(this.state.picking.qty_producing || 0) + 1;
            const out = await this.orm.call(
                "mrp.production",
                "barcode_update_qty_producing",
                [[this.resId], nextQty]
            );
            if (out && out.payload) {
                this.applyPayload(out.payload);
            }
            this.notifySuccess();
            return;
        }
        const pool = this.activeLines;
        const hit = pool.find((row) => row.product_id === prod.id);
        const res = await rpc("/stock_barcode/save_barcode_data", {
            model: "mrp.production",
            res_id: this.resId,
            write_vals: {
                line_id: hit ? hit.id : false,
                product_id: prod.id,
                qty_done: hit ? Number(hit.qty_done || 0) + 1 : 1,
                is_byproduct: this.isInByProductsMode,
            },
        });
        this.applyPayload(res);
        this.notifySuccess();
    },

    async handleLotScan(lotName, productId) {
        if (
            this.isManufacturing &&
            this.state.picking.product_tracking === "serial" &&
            (!productId || productId === this.state.picking.product_id)
        ) {
            const existing = (this.state.picking.lot_producing_ids || []).map((l) => l.name);
            if (existing.includes(lotName)) {
                this.notifyError(`Serial number ${lotName} is already assigned on this order.`);
                return;
            }
            const payload = await this.orm.call("mrp.production", "cb_save_mo_header", [
                [this.resId],
                {
                    lot_names: [...existing, lotName],
                    qty_producing: Math.max(
                        Number(this.state.picking.qty_producing || 0),
                        existing.length + 1
                    ),
                },
            ]);
            this.applyPayload(payload);
            this.notifySuccess();
            return;
        }
        await super.handleLotScan(lotName, productId);
    },

    async putInPack() {
        if (this.isManufacturing) {
            if (!this.resId) {
                this.notifyError("Scan or select a finished product before packing.");
                return;
            }
            try {
                const kwargs = this.isInByProductsMode
                    ? {
                          move_line_ids: (this.state.byproductLines || [])
                              .filter(
                                  (l) =>
                                      typeof l.id === "number" &&
                                      l.qty_done > 0 &&
                                      !l.result_package_id
                              )
                              .map((l) => l.id),
                      }
                    : {};
                const payload = await this.orm.call(
                    "mrp.production",
                    "action_put_in_pack",
                    [[this.resId]],
                    kwargs
                );
                this.applyPayload(payload);
                this.notifySuccess();
            } catch (err) {
                this.notifyError((err && err.data && err.data.message) || "Unable to pack items.");
            }
            return;
        }
        await super.putInPack();
    },

    async validateTransfer() {
        if (!this.isManufacturing) {
            await super.validateTransfer();
            return;
        }
        try {
            const outcome = await this.orm.call("mrp.production", "cb_validate_production", [
                [this.resId],
            ]);
            if (outcome && outcome.status === "action" && outcome.action) {
                if (outcome.data) {
                    this.applyPayload(outcome.data);
                }
                await this.action.doAction(outcome.action, {
                    onClose: async () => {
                        await this.onActionWizardClosed();
                        if (this.state.picking.state === "done") {
                            await this.onBack();
                        }
                    },
                });
                return;
            }
            this.notifySuccess("Manufacturing order produced.");
            await this.onBack();
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Production failed.");
        }
    },

    async confirmScrap() {
        if (this.isManufacturing) {
            try {
                const payload = await this.orm.call("mrp.production", "cb_scrap_mo_product", [
                    [this.resId],
                    this.state.scrapForm.product_id,
                    this.state.scrapForm.quantity,
                ]);
                this.applyPayload(payload);
                this.notifySuccess("Component scrapped.");
                this.closeSubView();
            } catch (err) {
                this.notifyError((err && err.data && err.data.message) || "Scrap failed.");
            }
            return;
        }
        await super.confirmScrap();
    },

    async printMoFinishedLabel(fmt) {
        if (!this.resId) {
            return;
        }
        const rpcMethod =
            fmt === "zpl" ? "action_print_finished_label_zpl" : "action_print_finished_label_pdf";
        try {
            const act = await this.orm.call("mrp.production", rpcMethod, [[this.resId]]);
            if (act && typeof act === "object") {
                await this.action.doAction(act);
            }
        } catch (err) {
            this.notifyError((err && err.data && err.data.message) || "Unable to print label.");
        }
    },

    async openMoAllocationReport() {
        if (!this.resId) {
            return;
        }
        await this.action.doAction("stock.stock_reception_action", {
            additionalContext: { default_production_ids: [this.resId] },
        });
    },
});
