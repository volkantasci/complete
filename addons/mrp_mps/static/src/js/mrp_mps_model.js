// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { EventBus, signal } from "@odoo/owl";
import { Mutex } from "@web/core/utils/concurrency";

export const DEFAULT_GROUPS = {
    starting_inventory: true,
    demand_forecast: true,
    actual_demand: false,
    actual_demand_year_minus_1: false,
    actual_demand_year_minus_2: false,
    indirect_demand: true,
    indirect_actual_demand: false,
    to_replenish: true,
    actual_replenishment: false,
    safety_stock: true,
    available_to_promise: false,
};

/**
 * Data model of the Master Production Schedule workspace.
 *
 * Keeps the visible schedules, the period columns, the company row groups and
 * the pagination state. Reloads are serialized through a Mutex and every state
 * change is broadcast on the internal EventBus so the view re-renders.
 */
export class MasterProductionScheduleModel {
    constructor(env, params = {}) {
        this.env = env;
        this.orm = env.services.orm;
        this.bus = new EventBus();
        this.mutex = new Mutex();
        this.rev = signal(0);
        this.domain = params.domain || [];
        this.context = params.context || {};
        this.periodScale = params.periodScale || null;
        this.offset = 0;
        this.limit = params.limit || 20;
        this.count = 0;
        this.dates = [];
        this.scheduleIds = [];
        this.schedules = {};
        this.groups = { ...DEFAULT_GROUPS };
        this.selectedIds = new Set();
        this.defaultPeriod = "month";
        this.manufacturingPeriod = "month";
        this.periodChoices = [];
        this.companyId = false;
        this.loading = false;
        this.error = null;
    }

    get currentScale() {
        return this.periodScale || this.manufacturingPeriod || "month";
    }

    get selectedScheduleIds() {
        return [...this.selectedIds];
    }

    get orderedSchedules() {
        return this.scheduleIds.map((id) => this.schedules[id]).filter(Boolean);
    }

    async load() {
        await this.mutex.exec(() => this._reload());
        this.rev.set(this.rev() + 1);
        this.bus.trigger("update");
    }

    async _reload() {
        this.loading = true;
        this.error = null;
        try {
            const searchModel = this.env.searchModel;
            const domain = searchModel && searchModel._getExpandedDomain
                ? await searchModel._getExpandedDomain()
                : this.domain;
            const result = await this.orm.call(
                "mrp.production.schedule",
                "get_mps_view_state",
                [domain, this.offset, this.limit, this.periodScale],
                { context: this.context }
            );
            this.dates = result.dates || [];
            this.scheduleIds = result.production_schedule_ids || [];
            this.count = result.count || 0;
            this.groups = { ...DEFAULT_GROUPS, ...(result.groups || {}) };
            this.defaultPeriod = result.default_period || "month";
            this.manufacturingPeriod = result.manufacturing_period || "month";
            this.periodChoices = result.manufacturing_period_types || [];
            this.companyId = result.company_id || false;
            await this._loadScheduleDetails();
        } catch (error) {
            this.error = String(error && error.message ? error.message : error);
        } finally {
            this.loading = false;
        }
    }

    async _loadScheduleDetails() {
        if (!this.scheduleIds.length) {
            this.schedules = {};
            return;
        }
        const states = await this.orm.call(
            "mrp.production.schedule",
            "get_production_schedule_view_state",
            [this.scheduleIds, this.periodScale],
            { context: this.context }
        );
        const next = {};
        for (const id of this.scheduleIds) {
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

    async toggleGroup(key, value) {
        this.groups = { ...this.groups, [key]: value };
        this.rev.set(this.rev() + 1);
        try {
            await this.orm.call("res.company", "save_company_settings", [{
                ["mrp_mps_show_" + key]: value,
            }]);
        } catch (_error) {
            // keep optimistic UI; server state reconciles on the next reload
        }
    }

    async setForecastQty(scheduleId, dateIndex, quantity) {
        await this.orm.call(
            "mrp.production.schedule",
            "set_forecast_qty",
            [[scheduleId], dateIndex, quantity, this.periodScale],
            { context: this.context }
        );
        await this._reloadImpacted(scheduleId);
    }

    async setReplenishQty(scheduleId, dateIndex, quantity) {
        await this.orm.call(
            "mrp.production.schedule",
            "set_replenish_qty",
            [[scheduleId], dateIndex, quantity, this.periodScale],
            { context: this.context }
        );
        await this._reloadImpacted(scheduleId);
    }

    async resetReplenishQty(scheduleId, dateIndex) {
        await this.orm.call(
            "mrp.production.schedule",
            "remove_replenish_qty",
            [[scheduleId], dateIndex, this.periodScale],
            { context: this.context }
        );
        await this._reloadImpacted(scheduleId);
    }

    async _reloadImpacted(scheduleId) {
        await this.mutex.exec(async () => {
            await this._loadScheduleDetails();
        });
        this.rev.set(this.rev() + 1);
        this.bus.trigger("update");
    }

    async orderSchedules(scheduleIds, dateIndex = null) {
        const result = await this.orm.call(
            "mrp.production.schedule",
            "action_replenish",
            [scheduleIds, !dateIndex],
            { context: this.context }
        );
        await this.load();
        return result;
    }

    toggleSelection(scheduleId, selected) {
        if (selected) {
            this.selectedIds.add(scheduleId);
        } else {
            this.selectedIds.delete(scheduleId);
        }
        this.rev.set(this.rev() + 1);
        this.bus.trigger("update");
    }

    selectAll(selected) {
        if (selected) {
            this.scheduleIds.forEach((id) => this.selectedIds.add(id));
        } else {
            this.selectedIds.clear();
        }
        this.rev.set(this.rev() + 1);
        this.bus.trigger("update");
    }

    async unlinkSchedules(ids) {
        if (!ids.length) {
            return;
        }
        await this.orm.unlink("mrp.production.schedule", ids);
        ids.forEach((id) => this.selectedIds.delete(id));
        await this.load();
    }

    async updateForecasts(scheduleIds) {
        return this.orm.call(
            "mrp.mps.forecast.suggestion",
            "action_open_suggest_forecasted_form_view",
            [scheduleIds]
        );
    }

    async changePage(direction) {
        if (direction === "next") {
            this.offset += this.limit;
        } else {
            this.offset = Math.max(0, this.offset - this.limit);
        }
        await this.load();
    }
}

