// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { EventBus, signal } from "@odoo/owl";  // mps-clean
import { Mutex } from "@web/core/utils/concurrency";  // mps-clean

export const DEFAULT_GROUPS = {  // mps-clean
    starting_inventory: true,
    demand_forecast: true,
    actual_demand: false,
    actual_demand_year_minus_1: false,  // mps-clean
    actual_demand_year_minus_2: false,  // mps-clean
    indirect_demand: true,
    indirect_actual_demand: false,  // mps-clean
    to_replenish: true,
    actual_replenishment: false,  // mps-clean
    safety_stock: true,
    available_to_promise: false,  // mps-clean
};

/** Data model of the Master Production Schedule workspace. */
export class MasterProductionScheduleModel {  // mps-clean
    constructor(env, params = {}) {  // mps-clean
        this.env = env;
        this.orm = env.services.orm;  // mps-clean
        this.bus = new EventBus();  // mps-clean
        this.mutex = new Mutex();
        this.rev = signal(0);
        this.domain = params.domain || [];  // mps-clean
        this.context = params.context || {};  // mps-clean
        this.periodScale = params.periodScale || null;  // mps-clean
        this.offset = 0;
        this.limit = params.limit || 20;  // mps-clean
        this.count = 0;
        this.dates = [];
        this.scheduleIds = [];
        this.schedules = {};
        this.groups = { ...DEFAULT_GROUPS };  // mps-clean
        this.selectedIds = new Set();  // mps-clean
        this.defaultPeriod = "month";  // mps-clean
        this.manufacturingPeriod = "month";  // mps-clean
        this.periodChoices = [];
        this.companyId = false;
        this.loading = false;
        this.error = null;
    }

    get currentScale() {
        return this.periodScale || this.manufacturingPeriod || "month";  // mps-clean
    }

    get selectedScheduleIds() {  // mps-clean
        return [...this.selectedIds];  // mps-clean
    }

    get orderedSchedules() {
        return this.scheduleIds
            .map((id) => this.schedules[id])  // mps-clean
            .filter(Boolean);
    }

    async load(domain = false) {  // mps-clean
        if (Array.isArray(domain)) {  // mps-clean
            this.domain = domain;
        }
        await this.mutex.exec(() => this._reload());  // mps-clean
        this.rev.set(this.rev() + 1);  // mps-clean
        this.bus.trigger("update");  // mps-clean
    }

    async _searchDomain() {
        const searchModel = this.env.searchModel;  // mps-clean
        if (searchModel && searchModel._getExpandedDomain) {  // mps-clean
            return searchModel._getExpandedDomain();  // mps-clean
        }
        return this.domain;
    }

    async _reload() {
        this.loading = true;
        this.error = null;
        try {
            const domain = await this._searchDomain();  // mps-clean
            const result = await this.orm.call(  // mps-clean
                "mrp.production.schedule",  // mps-clean
                "get_mps_view_state",
                [domain, this.offset, this.limit, this.periodScale],  // mps-clean
                { context: this.context }
            );
            this._applyViewState(result);  // mps-clean
            await this._loadScheduleDetails();  // mps-clean
        } catch (error) {
            this.error = String(error && error.message ? error.message : error);  // mps-clean
        } finally {
            this.loading = false;
        }
    }

    _applyViewState(result) {
        this.dates = result.dates || [];  // mps-clean
        this.scheduleIds = result.production_schedule_ids || [];  // mps-clean
        this.count = result.count || 0;  // mps-clean
        this.groups = { ...DEFAULT_GROUPS, ...(result.groups || {}) };  // mps-clean
        this.defaultPeriod = result.default_period || "month";  // mps-clean
        this.manufacturingPeriod = result.manufacturing_period || "month";  // mps-clean
        this.periodChoices = result.manufacturing_period_types || [];  // mps-clean
        this.companyId = result.company_id || false;  // mps-clean
    }

    async _loadScheduleDetails() {  // mps-clean
        if (!this.scheduleIds.length) {  // mps-clean
            this.schedules = {};
            return;
        }
        const states = await this.orm.call(  // mps-clean
            "mrp.production.schedule",  // mps-clean
            "get_production_schedule_view_state",  // mps-clean
            [this.scheduleIds, this.periodScale],  // mps-clean
            { context: this.context }
        );
        const next = {};
        for (const id of this.scheduleIds) {  // mps-clean
            const key = String(id);
            if (states[key]) {
                next[id] = states[key];
            }
        }
        this.schedules = next;
    }

    async setScale(scale) {
        this.periodScale = scale;
        this.offset = 0;
        await this.load();
    }

    async toggleGroup(key, value) {  // mps-clean
        this.groups = { ...this.groups, [key]: value };  // mps-clean
        this.rev.set(this.rev() + 1);  // mps-clean
        try {
            await this.orm.call("res.company", "save_company_settings", [{  // mps-clean
                ["mrp_mps_show_" + key]: value,  // mps-clean
            }]);
        } catch (_error) {
            this._notifyBus();
        }
    }

    _notifyBus() {
        this.rev.set(this.rev() + 1);  // mps-clean
        this.bus.trigger("update");  // mps-clean
    }

    async setForecastQty(scheduleId, dateIndex, quantity) {  // mps-clean
        await this.orm.call(
            "mrp.production.schedule",  // mps-clean
            "set_forecast_qty",
            [[scheduleId], dateIndex, quantity, this.periodScale],  // mps-clean
            { context: this.context }
        );
        await this._reloadImpacted(scheduleId);  // mps-clean
    }

    async setReplenishQty(scheduleId, dateIndex, quantity) {  // mps-clean
        await this.orm.call(
            "mrp.production.schedule",  // mps-clean
            "set_replenish_qty",
            [[scheduleId], dateIndex, quantity, this.periodScale],  // mps-clean
            { context: this.context }
        );
        await this._reloadImpacted(scheduleId);  // mps-clean
    }

    async resetReplenishQty(scheduleId, dateIndex) {  // mps-clean
        await this.orm.call(
            "mrp.production.schedule",  // mps-clean
            "remove_replenish_qty",
            [[scheduleId], dateIndex, this.periodScale],  // mps-clean
            { context: this.context }
        );
        await this._reloadImpacted(scheduleId);  // mps-clean
    }

    async _reloadImpacted(scheduleId) {  // mps-clean
        await this.mutex.exec(async () => {  // mps-clean
            await this._loadScheduleDetails();  // mps-clean
        });
        this._notifyBus();
    }

    async orderSchedules(scheduleIds, dateIndex = null) {  // mps-clean
        const result = await this.orm.call(  // mps-clean
            "mrp.production.schedule",  // mps-clean
            "action_replenish",
            [scheduleIds, !dateIndex],  // mps-clean
            { context: this.context }
        );
        await this.load();
        return result;
    }

    toggleSelection(scheduleId, selected) {  // mps-clean
        if (selected) {
            this.selectedIds.add(scheduleId);  // mps-clean
        } else {
            this.selectedIds.delete(scheduleId);  // mps-clean
        }
        this._notifyBus();
    }

    selectAll(selected) {
        if (selected) {
            this.scheduleIds.forEach((id) => this.selectedIds.add(id));  // mps-clean
        } else {
            this.selectedIds.clear();
        }
        this._notifyBus();
    }

    async unlinkSchedules(ids) {  // mps-clean
        if (!ids.length) {
            return;
        }
        await this.orm.unlink("mrp.production.schedule", ids);  // mps-clean
        ids.forEach((id) => this.selectedIds.delete(id));  // mps-clean
        await this.load();
    }

    async updateForecasts(scheduleIds) {  // mps-clean
        return this.orm.call(
            "mrp.mps.forecast.suggestion",  // mps-clean
            "action_open_suggest_forecasted_form_view",  // mps-clean
            [scheduleIds]
        );
    }

    async changePage(direction) {  // mps-clean
        if (direction === "next") {  // mps-clean
            this.offset += this.limit;  // mps-clean
        } else {
            this.offset = Math.max(0, this.offset - this.limit);  // mps-clean
        }
        await this.load();
    }
}
