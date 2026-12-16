// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";

function isoDate(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

function monthBounds(anchorDate) {
    const base = anchorDate ? new Date(`${anchorDate}T00:00:00`) : new Date();
    const valid = Number.isNaN(base.getTime()) ? new Date() : base;
    return {
        start: isoDate(new Date(valid.getFullYear(), valid.getMonth(), 1)),
        stop: isoDate(new Date(valid.getFullYear(), valid.getMonth() + 1, 0)),
    };
}

export const timesheetKpiService = {  // kpi data service
    dependencies: ["orm"],
    start(env, { orm }) {
        const inflight = new Map();
        async function fetchKpi(dateStart, dateStop) {
            const bounds = monthBounds(dateStart);
            const start = bounds.start;
            const stop = bounds.stop;
            const key = `${start}|${stop}`;
            if (inflight.has(key)) {
                return inflight.get(key);
            }
            const promise = orm
                .call("account.analytic.line", "get_kpi_data", [start, stop])
                .catch(() => null)
                .finally(() => {
                    inflight.delete(key);
                });
            inflight.set(key, promise);
            return promise;
        }
        return { fetchKpi, refresh: fetchKpi };
    },
};

registry.category("services").add("timesheet_kpi", timesheetKpiService);
