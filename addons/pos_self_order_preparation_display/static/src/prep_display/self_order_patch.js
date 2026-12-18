/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { patch } from "@web/core/utils/patch";
import { signal } from "@odoo/owl";
import { Order, PrepDisplay } from "@pos_enterprise/prep_display/prep_display";
import { PrepDisplayService } from "@pos_enterprise/prep_display/prep_display_service";

function standIndex(src) {
    const order = src?.order || src;
    const raw = order?.table_stand_number;
    if (raw === undefined || raw === null || raw === "") {
        return null;
    }
    const value = parseInt(String(raw).replace(/[^0-9]/g, ""), 10);
    if (Number.isNaN(value)) {
        return null;
    }
    return value % 9;
}

function setupPaperTracking(service) {
    if (!service || service._selfOrderPaperBound) {
        return;
    }
    service._selfOrderPaperBound = true;
    if (!service.paperAlerts) {
        service.paperAlerts = signal([]);
    }
    service.clearPaperAlert = (configId) => {
        const next = (service.paperAlerts() || []).filter((item) => item.id !== configId);
        service.paperAlerts.set(next);
        return next;
    };
    service.dismissPaperAlert = async (configId) => {
        service.clearPaperAlert(configId);
        try {
            return await service.orm.call("pos.prep.display", "change_paper_status", [
                configId,
                true,
            ]);
        } catch (error) {
            console.warn("Could not persist paper alert dismissal:", error);
            return null;
        }
    };
    const token = service.display?.access_token || "";
    if (token && service.bus && typeof service.bus.subscribe === "function") {
        service.bus.subscribe(token + "-PAPER_STATUS", (payload) => {
            if (!payload) {
                return;
            }
            if (payload.has_paper === false) {
                const current = service.paperAlerts() || [];
                if (!current.some((item) => item.id === payload.id)) {
                    service.paperAlerts.set([...current, payload]);
                }
            } else if (payload.has_paper === true) {
                service.clearPaperAlert(payload.id);
            }
        });
    }
}

patch(PrepDisplayService.prototype, {
    setup(...args) {
        const res = super.setup(...args);
        setupPaperTracking(this);
        return res;
    },
});

patch(PrepDisplay.prototype, {
    setup(...args) {
        const res = super.setup(...args);
        if (this.service) {
            setupPaperTracking(this.service);
        }
        if (this.state && !("paperDropdownOpen" in this.state)) {
            this.state.paperDropdownOpen = false;
        }
        return res;
    },
    get paperAlerts() {
        return this.service?.paperAlerts ? this.service.paperAlerts() || [] : [];
    },
    get paperAlertCount() {
        return this.paperAlerts.length;
    },
    togglePaperDropdown() {
        this.state.paperDropdownOpen = !this.state.paperDropdownOpen;
    },
    async clearPaperAlert(configId) {
        if (this.service?.dismissPaperAlert) {
            await this.service.dismissPaperAlert(configId);
        }
        this.state.paperDropdownOpen = false;
    },
    async onClickPaperAlert(configId) {
        await this.clearPaperAlert(configId);
    },
});

patch(Order.prototype, {
    get cardColor() {
        const index = standIndex(this);
        if (index !== null) {
            return "o_pdis_card_color_" + index;
        }
        return super.cardColor;
    },
});
