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

export const timesheetLeaderboardService = {  // leaderboard data service
    dependencies: ["orm"],
    start(env, { orm }) {
        const inflight = new Map();
        async function fetchRanking(dateStart, dateStop, fetchTip = false) {
            const bounds = monthBounds(dateStart);
            const start = bounds.start;
            const stop = bounds.stop;
            const key = `${start}|${stop}|${fetchTip ? 1 : 0}`;
            if (inflight.has(key)) {
                return inflight.get(key);
            }
            const companyIds = Array.isArray(env.services.company?.activeCompanyIds)
                ? env.services.company.activeCompanyIds
                : undefined;
            const kwargs = companyIds ? { context: { allowed_company_ids: companyIds } } : {};
            const promise = orm
                .call("res.company", "get_timesheet_ranking_data", [start, stop, fetchTip], kwargs)
                .then((data) => ({
                    ranking: (data && data.ranking) || [],
                    allRanking: (data && (data.all_ranking || data.ranking)) || [],
                    tip: (data && data.tip) || null,
                    showLeaderboard: Boolean(data && data.show_leaderboard),
                }))
                .catch(() => ({ ranking: [], allRanking: [], tip: null, showLeaderboard: false }))
                .finally(() => {
                    inflight.delete(key);
                });
            inflight.set(key, promise);
            return promise;
        }
        return { fetchRanking, refresh: fetchRanking };
    },
};

registry.category("services").add("timesheet_leaderboard", timesheetLeaderboardService);
