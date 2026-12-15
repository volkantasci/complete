// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { proxy } from "@odoo/owl";
import { registry } from "@web/core/registry";

function isoDate(d) {
    const y = d.getFullYear();
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${y}-${m}-${day}`;
}

export const timesheetKpiService = {  // kpi data service
    dependencies: ["orm"],
    async start(env, { orm }) {
        const state = proxy({
            dateStart: "",
            dateStop: "",
            data: null,
            loading: false,
        });
        async function refresh(dateStart, dateStop) {
            const now = new Date();
            const start = dateStart || isoDate(new Date(now.getFullYear(), now.getMonth(), 1));
            const stop = dateStop || isoDate(new Date(now.getFullYear(), now.getMonth() + 1, 0));
            state.dateStart = start;
            state.dateStop = stop;
            state.loading = true;
            try {
                state.data = await orm.call("account.analytic.line", "get_kpi_data", [start, stop]);
            } catch {
                state.data = null;
            } finally {
                state.loading = false;
            }
            return state.data;
        }
        return { state, refresh };
    },
};

registry.category("services").add("timesheet_kpi", timesheetKpiService);  // register kpi service
