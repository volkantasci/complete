// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";

const MONTH_LABELS = [
    "May 2026",
    "June 2026",
    "July 2026",
    "August 2026",
    "September 2026",
    "October 2026",
];

function buildSampleCohortReport(params) {
    const kwargs = (params && params.kwargs) || {};
    const isChurn = kwargs.mode === "churn";
    const rows = MONTH_LABELS.map((label, rIdx) => {
        const baseVal = 5 + (rIdx % 3);
        const visibleCount = MONTH_LABELS.length - rIdx;
        const columns = [];
        for (let c = 0; c < 16; c++) {
            if (c >= visibleCount) {
                columns.push({ value: "-", churn_value: "-", percentage: "" });
            } else {
                const retPct = Math.max(15, 85 - c * 14 - (rIdx % 2) * 5);
                const pct = isChurn ? 100 - retPct : retPct;
                const val = Math.max(1, Math.round((baseVal * retPct) / 100));
                columns.push({
                    value: val,
                    churn_value: baseVal - val,
                    percentage: pct,
                    domain: [],
                    period: label,
                });
            }
        }
        return {
            date: label,
            value: baseVal,
            domain: [],
            columns,
        };
    });

    const columns_avg = {};
    for (let c = 0; c < 16; c++) {
        let num = 0;
        let den = 0;
        let count = 0;
        for (const r of rows) {
            const cell = r.columns[c];
            if (cell.percentage !== "") {
                num += cell.percentage * r.value;
                den += r.value;
                count += 1;
            }
        }
        columns_avg[String(c)] = {
            percentage: count && den ? Math.round((num / den) * 10) / 10 : 0,
            count,
        };
    }

    return {
        rows,
        avg: { avg_value: 6, columns_avg },
    };
}

if (!registry.category("sample_server").contains("get_cohort_data")) {
    registry.category("sample_server").add("get_cohort_data", buildSampleCohortReport);
}
