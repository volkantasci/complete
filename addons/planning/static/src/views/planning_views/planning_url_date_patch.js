// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { browser } from "@web/core/browser/browser";
import { Domain } from "@web/core/domain";
import { patch } from "@web/core/utils/patch";
import { RelationalModel } from "@web/model/relational_model/relational_model";
import { CalendarModel } from "@web/views/calendar/calendar_model";

/**
 * R11: URL date scoping on the non-Gantt planning views (calendar, list, kanban, pivot,
 * graph). The 045 package names the relational model (calendar/list/kanban/pivot/graph).
 * The domain window: a shift is kept when its start is on or before the end of the window
 * and its end is on or after the start of the window.
 */
export function getPlanningUrlDateDomain() {
    const params = new URLSearchParams(browser.location.search || "");
    const dateStart = params.get("date_start");
    const dateEnd = params.get("date_end");
    if (!dateStart && !dateEnd) {
        return null;
    }
    const domain = [];
    if (dateEnd) {
        domain.push(["start_datetime", "<=", `${String(dateEnd).slice(0, 10)} 23:59:59`]);
    }
    if (dateStart) {
        domain.push(["end_datetime", ">=", `${String(dateStart).slice(0, 10)} 00:00:00`]);
    }
    return domain.length ? domain : null;
}

patch(RelationalModel.prototype, {
    setup(params, services) {
        super.setup(params, services);
        // R11 scopes Planning's non-Gantt views only; every other backend model
        // must ignore planning's date_start/date_end URL parameters.
        if (params.config?.resModel === "planning.slot") {
            this.urlDateDomain =
                params.state?.urlDateDomain || getPlanningUrlDateDomain();
        } else {
            this.urlDateDomain = null;
        }
    },

    async load(params = {}) {
        if (this.urlDateDomain?.length && "domain" in params) {
            params = {
                ...params,
                domain: Domain.and([params.domain || [], this.urlDateDomain]).toList(),
            };
        }
        return super.load(params);
    },

    exportState() {
        const state = super.exportState();
        if (this.urlDateDomain?.length) {
            state.urlDateDomain = this.urlDateDomain;
        }
        return state;
    },
});

patch(CalendarModel.prototype, {
    setup(params, services) {
        super.setup(params, services);
        if (params.resModel === "planning.slot") {
            this.urlDateDomain = params.urlDateDomain || getPlanningUrlDateDomain();
        } else {
            this.urlDateDomain = null;
        }
    },

    getBaseDomain() {
        const base = super.getBaseDomain();
        if (this.urlDateDomain?.length) {
            return Domain.and([base || [], this.urlDateDomain]).toList();
        }
        return base;
    },

    get exportedState() {
        const state = super.exportedState;
        if (this.urlDateDomain?.length) {
            state.urlDateDomain = this.urlDateDomain;
        }
        return state;
    },
});
