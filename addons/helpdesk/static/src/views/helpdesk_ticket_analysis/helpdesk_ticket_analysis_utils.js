// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Domain } from "@web/core/domain";

const REPORT_ONLY_FIELDS = new Set([
    "ticket_deadline_hours",
    "ticket_close_hours",
    "ticket_open_hours",
    "ticket_assignation_hours",
    "rating_avg",
    "sla_status_failed",
    "sla_exceeded_hours",
    "ticket_closed",
    "sla_stage_id",
    "sla_status",
    "sla_id",
]);

/**
 * Translate a `helpdesk.ticket.report.analysis` drill-down domain into a valid
 * `helpdesk.ticket` domain by remapping `ticket_id` -> `id` and replacing
 * report-only measure leaves with a tautology.
 */
export function remapAnalysisDomain(rawDomain) {
    let list;
    try {
        list = new Domain(rawDomain || []).toList();
    } catch {
        list = Array.isArray(rawDomain) ? rawDomain : [];
    }
    return list.map((item) => {
        if (Array.isArray(item) && item.length === 3) {
            const [field, op, val] = item;
            if (field === "ticket_id") {
                return ["id", op, val];
            }
            if (REPORT_ONLY_FIELDS.has(field)) {
                return [1, "=", 1];
            }
        }
        return item;
    });
}
