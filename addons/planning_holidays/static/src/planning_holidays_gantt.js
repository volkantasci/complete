// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { deserializeDateTime } from "@web/core/l10n/dates";
import { patch } from "@web/core/utils/patch";
import {
    CompleteGanttModel,
    CompleteGanttRenderer,
} from "@planning/views/planning_gantt/planning_gantt";

/**
 * Planning Time Off: shades the requested (not yet approved) time off of the
 * resource rows on the Planning schedule, so a planner sees pending requests
 * the same way approved ones are shaded by the server unavailability.
 *
 * The server attaches `time_offs`: `{resourceId: [{start, stop, state, name, type}]}`
 * with `state` in approved | requested | holiday. Approved leaves and public
 * holidays are already part of the schedule unavailability; only the pending
 * requests get the hatched overlay here.
 */
const REQUESTED = "requested";

function columnOverlaps(column, entry) {
    const from = column.start.toMillis();
    const to = column.stop.toMillis();
    return entry.start < to && entry.stop > from;
}

function parseTimeOffs(raw) {
    const parsed = {};
    for (const [resId, entries] of Object.entries(raw || {})) {
        parsed[resId] = (entries || [])
            .map((entry) => ({
                start: entry.start ? deserializeDateTime(entry.start) : null,
                stop: entry.stop ? deserializeDateTime(entry.stop) : null,
                state: entry.state,
                name: entry.name || "",
                type: entry.type || "",
            }))
            .filter((entry) => entry.start && entry.stop);
    }
    return parsed;
}

function markRequestedCells(rows, data) {
    const timeOffs = data.timeOffs || {};
    const byResId = new Map();
    for (const [resId, entries] of Object.entries(timeOffs)) {
        const requested = (entries || []).filter((entry) => entry.state === REQUESTED);
        if (requested.length) {
            byResId.set(String(resId), requested);
        }
    }
    if (!byResId.size) {
        return rows;
    }
    const visit = (row) => {
        if (row.children) {
            row.children = row.children.map(visit);
            return row;
        }
        const own =
            row.fieldName === "resource_ids"
                ? byResId.get(String(row.resId))
                : undefined;
        if (!own || !row.cells) {
            return row;
        }
        row.cells = row.cells.map((cell) => {
            const column = data.columns[cell.column];
            if (!column || cell.folded) {
                return cell;
            }
            const hit = own.some((entry) => columnOverlaps(column, entry));
            if (!hit) {
                return cell;
            }
            const className = `${cell.className || ""} o_planning_time_off_requested`.trim();
            return { ...cell, className };
        });
        return row;
    };
    return rows.map(visit);
}

patch(CompleteGanttModel.prototype, {
    _commit(request, result) {
        this._timeOffs = parseTimeOffs(result.time_offs);
        super._commit(request, result);
    },
    _publish() {
        super._publish();
        this._data.timeOffs = this._timeOffs || {};
    },
});

patch(CompleteGanttRenderer.prototype, {
    _buildRows(data, unavailable, fold) {
        return markRequestedCells(super._buildRows(data, unavailable, fold), data);
    },
});
