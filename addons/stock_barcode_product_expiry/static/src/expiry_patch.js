// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { rpc } from "@web/core/network/rpc";
import { patch } from "@web/core/utils/patch";
import { StockBarcodeClientAction } from "@stock_barcode/js/barcode_client_action";

function parseUtcServerStamp(stamp) {
    if (!stamp) {
        return null;
    }
    const iso = String(stamp).includes("T")
        ? String(stamp)
        : `${String(stamp).replace(" ", "T")}Z`;
    const dt = new Date(iso);
    return Number.isNaN(dt.getTime()) ? null : dt;
}

function padTwo(num) {
    return String(num).padStart(2, "0");
}

function defaultExpiryStamp(baseStamp, offsetDays) {
    const anchor = parseUtcServerStamp(baseStamp) || new Date();
    const days = Number(offsetDays || 0);
    const target = new Date(anchor.getTime() + days * 86400 * 1000);
    return `${target.getUTCFullYear()}-${padTwo(target.getUTCMonth() + 1)}-${padTwo(target.getUTCDate())} 12:00:00`;
}

patch(StockBarcodeClientAction.prototype, {
    get isExpiryDateReadonly() {
        const form = this.state.editForm;
        return Boolean(form && form.lot_id);
    },

    get isEditLotExpired() {
        const form = this.state.editForm;
        if (!form || !form.use_expiration_date) {
            return false;
        }
        if (form.is_expired) {
            return true;
        }
        const dt = parseUtcServerStamp(form.expiration_date);
        return Boolean(dt && dt.getTime() < Date.now());
    },

    formatLineLotExpiry(line) {
        if (!line || !line.use_expiration_date || !line.lot_name || !line.expiration_date) {
            return "";
        }
        const dt = parseUtcServerStamp(line.expiration_date);
        if (!dt) {
            return "";
        }
        return `${padTwo(dt.getUTCMonth() + 1)}/${padTwo(dt.getUTCDate())}/${dt.getUTCFullYear()}`;
    },

    formatEditExpiryReadonly(stamp) {
        const dt = parseUtcServerStamp(stamp);
        if (!dt) {
            return "";
        }
        return dt.toLocaleString("en-US", {
            month: "short",
            day: "numeric",
            hour: "numeric",
            minute: "2-digit",
        });
    },

    toDateTimeLocalInput(stamp) {
        if (!stamp) {
            return "";
        }
        const raw = String(stamp).replace(" ", "T");
        return raw.slice(0, 16);
    },

    buildEditFormFromLine(line) {
        const form = super.buildEditFormFromLine(line);
        form.lot_id = line.lot_id || false;
        form.use_expiration_date = Boolean(line.use_expiration_date);
        form.expiration_time = Number(line.expiration_time || 0);
        form.is_expired = Boolean(line.is_expired);
        form.expiration_date = line.expiration_date || "";
        return form;
    },

    buildNewEditForm(defaultLoc) {
        const form = super.buildNewEditForm(defaultLoc);
        form.use_expiration_date = false;
        form.expiration_time = 0;
        form.is_expired = false;
        form.expiration_date = "";
        return form;
    },

    onPickEditProduct(prod) {
        super.onPickEditProduct(prod);
        const form = this.state.editForm;
        if (!form) {
            return;
        }
        form.use_expiration_date = Boolean(prod.use_expiration_date);
        form.expiration_time = Number(prod.expiration_time || 0);
        form.is_expired = false;
        if (form.use_expiration_date && !form.expiration_date) {
            form.expiration_date = defaultExpiryStamp(
                this.state.picking && this.state.picking.scheduled_date,
                form.expiration_time
            );
        }
    },

    onEditFieldUpdated(field, value) {
        super.onEditFieldUpdated(field, value);
        const form = this.state.editForm;
        if (field === "lot_name" && form && form.use_expiration_date) {
            form.lot_id = false;
            form.is_expired = false;
            if (value && !form.expiration_date) {
                form.expiration_date = defaultExpiryStamp(
                    this.state.picking && this.state.picking.scheduled_date,
                    form.expiration_time
                );
            }
        }
    },

    buildSaveLineVals(form) {
        const vals = super.buildSaveLineVals(form);
        if (form.use_expiration_date && form.expiration_date) {
            vals.expiration_date = form.expiration_date;
        }
        return vals;
    },

    async parseIncomingBarcode(rawCode) {
        if (await super.parseIncomingBarcode(rawCode)) {
            return true;
        }
        if (this.isInventory || !this.resId || !rawCode || rawCode.length < 8) {
            return false;
        }
        const looksGs1 =
            rawCode.includes("(17)") ||
            rawCode.includes("(15)") ||
            rawCode.startsWith("01") ||
            rawCode.startsWith("17") ||
            rawCode.startsWith("15");
        if (!looksGs1) {
            return false;
        }
        const parsed = await this.orm.call("stock.picking", "parse_gs1_expiry_barcode", [rawCode]);
        if (!parsed || !parsed.matched) {
            return false;
        }
        const target =
            (parsed.product_id &&
                this.state.lines.find((row) => row.product_id === parsed.product_id)) ||
            this.selectedLine;
        const payloadVals = {
            qty_done: target ? Math.max(1, target.qty_done || 1) : 1,
        };
        if (target) {
            payloadVals.line_id = target.id;
            payloadVals.picking_id = target.picking_id || false;
            payloadVals.product_id = target.product_id;
        } else if (parsed.product_id) {
            payloadVals.product_id = parsed.product_id;
        } else {
            return false;
        }
        if (parsed.lot_name) {
            payloadVals.lot_name = parsed.lot_name;
        }
        if (parsed.expiration_date) {
            payloadVals.expiration_date = parsed.expiration_date;
        }
        const res = await rpc("/stock_barcode/save_barcode_data", {
            model: this.modelName,
            res_id: this.resId,
            write_vals: payloadVals,
        });
        this.applyPayload(res);
        this.notifySuccess();
        return true;
    },
});
