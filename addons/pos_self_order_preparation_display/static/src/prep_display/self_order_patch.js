/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";  // pdis-bridge
import { signal } from "@odoo/owl";  // pdis-bridge
import { Navbar, Order } from "@pos_enterprise/prep_display/prep_display";  // pdis-bridge
import { PrepDisplayService } from "@pos_enterprise/prep_display/prep_display_service";  // pdis-bridge

function standColorIndex(src) {  // pdis-bridge
    const order = src?.order || src;  // pdis-bridge
    const raw = order?.table_stand_number;  // pdis-bridge
    if (raw === undefined || raw === null || raw === "") {  // pdis-bridge
        return null;
    }
    const value = parseInt(String(raw).replace(/[^0-9]/g, ""), 10);  // pdis-bridge
    if (Number.isNaN(value)) {  // pdis-bridge
        return null;
    }
    return value % 9;
}

function bindPaperAlerts(service) {  // pdis-bridge
    if (!service || service._selfOrderPaperBound) {  // pdis-bridge
        return;
    }
    service._selfOrderPaperBound = true;  // pdis-bridge
    if (!service.paperAlerts) {  // pdis-bridge
        service.paperAlerts = signal([]);  // pdis-bridge
    }
    service.removePaperAlert = (configId) => {  // pdis-bridge
        const next = (service.paperAlerts() || []).filter((item) => item.id !== configId);  // pdis-bridge
        service.paperAlerts.set(next);  // pdis-bridge
        return next;
    };
    service.dismissPaperAlert = async (configId) => {  // pdis-bridge
        service.removePaperAlert(configId);  // pdis-bridge
        try {
            return await service.orm.call("pos.prep.display", "change_paper_status", [configId, true]);  // pdis-bridge
        } catch (error) {
            console.warn("Could not persist paper alert dismissal:", error);  // pdis-bridge
            return null;
        }
    };
    const token = service.display?.access_token || "";  // pdis-bridge
    if (token && service.bus && typeof service.bus.subscribe === "function") {  // pdis-bridge
        service.bus.subscribe(token + "-PAPER_STATUS", (payload) => {  // pdis-bridge
            if (!payload) {
                return;
            }
            if (payload.has_paper === false) {  // pdis-bridge
                const current = service.paperAlerts() || [];  // pdis-bridge
                if (!current.some((item) => item.id === payload.id)) {  // pdis-bridge
                    service.paperAlerts.set([...current, payload]);  // pdis-bridge
                }
            } else if (payload.has_paper === true) {  // pdis-bridge
                service.removePaperAlert(payload.id);  // pdis-bridge
            }
        });
    }
}

patch(PrepDisplayService.prototype, {  // pdis-bridge
    setup(...args) {
        const out = super.setup(...args);  // pdis-bridge
        bindPaperAlerts(this);
        return out;
    },
    _applyPayload(payload) {
        const out = super._applyPayload(payload);  // pdis-bridge
        const configs = this.data().configs || [];  // pdis-bridge
        const offline = [];
        for (const cfg of configs) {  // pdis-bridge
            if (cfg && cfg.has_paper === false) {  // pdis-bridge
                offline.push({ id: cfg.id, name: cfg.name || "POS " + cfg.id, has_paper: false });  // pdis-bridge
            }
        }
        if (offline.length) {
            const current = (this.paperAlerts && this.paperAlerts()) || [];  // pdis-bridge
            const merged = offline.slice();  // pdis-bridge
            for (const item of current) {  // pdis-bridge
                if (!merged.some((other) => other.id === item.id)) {  // pdis-bridge
                    merged.push(item);
                }
            }
            this.paperAlerts.set(merged);  // pdis-bridge
        }
        return out;
    },
});

patch(Navbar.prototype, {
    get paperAlerts() {
        return this.service?.paperAlerts ? this.service.paperAlerts() || [] : [];  // pdis-bridge
    },
    get paperAlertCount() {
        return this.paperAlerts.length;  // pdis-bridge
    },
    togglePaperDropdown() {
        if (!this.state) {
            return;
        }
        this.state.paperDropdownOpen = !this.state.paperDropdownOpen;  // pdis-bridge
    },
    async clearPaperAlert(configId) {  // pdis-bridge
        if (this.service?.dismissPaperAlert) {  // pdis-bridge
            await this.service.dismissPaperAlert(configId);  // pdis-bridge
        }
        if (this.state) {
            this.state.paperDropdownOpen = false;  // pdis-bridge
        }
    },
    async onClickPaperAlert(configId) {  // pdis-bridge
        await this.clearPaperAlert(configId);  // pdis-bridge
    },
});

patch(Order.prototype, {
    get cardColor() {
        const index = standColorIndex(this);  // pdis-bridge
        if (index !== null) {
            return "o_pdis_card_color_" + index;  // pdis-bridge
        }
        return super.cardColor;
    },
});
