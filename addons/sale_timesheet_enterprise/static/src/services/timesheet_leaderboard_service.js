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

export const timesheetLeaderboardService = {  // leaderboard data service
    dependencies: ["orm"],
    async start(env, { orm }) {
        const state = proxy({
            dateStart: "",
            dateStop: "",
            ranking: [],
            tip: null,
            loading: false,
        });
        async function refresh(dateStart, dateStop, fetchTip = false) {
            const now = new Date();
            const start = dateStart || isoDate(new Date(now.getFullYear(), now.getMonth(), 1));
            const stop = dateStop || isoDate(new Date(now.getFullYear(), now.getMonth() + 1, 0));
            state.dateStart = start;
            state.dateStop = stop;
            state.loading = true;
            try {
                const data = await orm.call(
                    "res.company",
                    "get_timesheet_ranking_data",
                    [start, stop, fetchTip],
                    { context: { allowed_company_ids: env.services.company?.availableCompanies ? env.services.company.availableCompanies : undefined } }
                );
                state.ranking = (data && data.ranking) || [];
                state.tip = (data && data.tip) || null;
            } catch {
                state.ranking = [];
                state.tip = null;
            } finally {
                state.loading = false;
            }
            return state;
        }
        return { state, refresh };
    },
};

registry.category("services").add("timesheet_leaderboard", timesheetLeaderboardService);  // register leaderboard
