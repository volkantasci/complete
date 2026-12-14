// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { deserializeDateTime } from "@web/core/l10n/dates";
import { TimelineModel } from "@web_gantt/timeline_model";

/** The grouping fields whose rows carry HR contract working periods (R7). */
const WORKING_PERIOD_FIELDS = ["user_ids", "user_id"];

/**
 * Adds the contract working-period behavior to any timeline model base (R7):
 * deserializes the ``working_periods`` answer — the contract intervals of
 * each assignee or manager — and publishes it beside the rows so the renderer
 * can shade the cells falling outside them. Composable, so the enterprise
 * Task Gantt model (header markers included) can carry both answers.
 */
export function withWorkingPeriods(Base) {
    return class WorkingPeriodsModel extends Base {
        _commit(request, result) {
            this._workingPeriods = this._parseWorkingPeriods(result);
            super._commit(request, result);
        }

        /** ``{userId: [{start, stop}, ...]}`` with ``DateTime``s; a null stop is open-ended. */
        _parseWorkingPeriods(result) {
            const parsed = {};
            for (const [id, periods] of Object.entries(result.working_periods || {})) {
                parsed[id] = (periods || []).map(([start, stop]) => ({
                    start: start ? deserializeDateTime(start) : null,
                    stop: stop ? deserializeDateTime(stop) : null,
                }));
            }
            return parsed;
        }

        _publish() {
            super._publish();
            this._data.workingPeriods = this._workingPeriods || {};
            this._data.workingPeriodsField = this._workingPeriodsField();
        }

        /** The grouping field the working periods are keyed by, or null when there is none. */
        _workingPeriodsField() {
            return WORKING_PERIOD_FIELDS.find((name) => this.groupBy.includes(name)) || null;
        }
    };
}

/**
 * Base model of the project Gantt variants: deserializes the ``working_periods``
 * answer and publishes it beside the rows for the contract day-off shading.
 */
export class WorkingPeriodsTimelineModel extends withWorkingPeriods(TimelineModel) {}

/**
 * True when any working period touches the column's interval. A null bound is
 * open: an open-ended contract covers everything from its start onwards.
 */
function covers(periods, column) {
    const from = column.start.toMillis();
    const to = column.stop.toMillis();
    return periods.some(({ start, stop }) => {
        const periodFrom = start ? start.toMillis() : -Infinity;
        const periodTo = stop ? stop.toMillis() : Infinity;
        return periodFrom < to && periodTo > from;
    });
}

/**
 * R7: adds the day-off class to the cells of every row belonging to a user
 * whose contract working periods do not cover the cell's interval. Rows follow
 * the owner inheritance of the unavailable shading: a row of a user grouping
 * takes the periods of its group (or of the group above it); the group rows
 * with children stay plain, as in the shared timeline.
 */
export function shadeWorkingPeriodGaps(rows, data) {
    const field = data.workingPeriodsField;
    const periodsByUser = data.workingPeriods || {};
    if (!field || !Object.keys(periodsByUser).length) {
        return rows;
    }
    const gapsByRow = new Map();
    const visit = (rows, owner) => {
        for (const row of rows) {
            const own = row.fieldName === field ? row.resId : owner;
            if (!row.isGroup && own !== null && own !== undefined) {
                const periods = periodsByUser[own];
                if (periods) {
                    const gaps = new Set();
                    data.columns.forEach((column, index) => {
                        if (!covers(periods, column)) {
                            gaps.add(index);
                        }
                    });
                    if (gaps.size) {
                        gapsByRow.set(row.id, gaps);
                    }
                }
            }
            visit(row.children, own);
        }
    };
    visit(data.rows, null);
    if (!gapsByRow.size) {
        return rows;
    }
    for (const descriptor of rows) {
        const gaps = gapsByRow.get(descriptor.row.id);
        if (!gaps) {
            continue;
        }
        descriptor.cells = descriptor.cells.map((cell) =>
            gaps.has(cell.column)
                ? { ...cell, className: `${cell.className} o_user_has_no_working_periods`.trim() }
                : cell
        );
    }
    return rows;
}