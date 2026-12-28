// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { TIMELINE_SCALES } from "@web_gantt/timeline_dates";
import { TimelineModel } from "@web_gantt/timeline_model";
import { isHalfDayPrecision, lunchRoundedParts } from "./employee_layout";

const { DateTime } = luxon;

/** The employee field whose grouping is sent last (R2). */
const EMPLOYEE_FIELD = "employee_id";

/**
 * The model of the employee variant of the Gantt view: it hands the user's search to the server
 * (R3), moves the employee grouping last (R2), builds a range chosen from the menu around today
 * when today is displayed (R6) and draws a pill over two half days on one of them at lunch (R8).
 */
export class EmployeeTimelineModel extends TimelineModel {
    /** R3: the user's own conditions (filters, search field, favourites) as the context key. */
    async load(searchParams = {}) {
        this._userDomain = this._readUserDomain(searchParams);
        const groupedBy = this._getGroupedBy(searchParams.groupBy);
        return super.load({ ...searchParams, groupBy: groupedBy });
    }

    /**
     * R2: the grouping sent with the data request. The search model's grouping list is kept
     * unchanged when it does not hold the employee field; otherwise the employee grouping is
     * moved to the last position, whatever place the search menu gave it. The search menu keeps
     * showing the user's selected facets in their chosen order; only the request changes.
     * @param {string[]} [groupBy]
     * @returns {string[]}
     */
    _getGroupedBy(groupBy) {
        const list = [...(groupBy || [])];
        const index = list.indexOf(EMPLOYEE_FIELD);
        if (index === -1) {
            return list;
        }
        list.splice(index, 1);
        list.push(EMPLOYEE_FIELD);
        return list;
    }

    /**
     * The search conditions without the action's domain, the grouping and the period.
     * @returns {Array}
     */
    _readUserDomain(searchParams) {
        const searchModel = this.env.searchModel;
        if (searchModel && typeof searchModel._getDomain === "function") {
            return searchModel._getDomain({ withGlobal: false });
        }
        return searchParams.domain || [];
    }

    _request(range, offset) {
        const request = super._request(range, offset);
        request.kwargs.context = { ...request.kwargs.context, user_domain: this._userDomain || [] };
        return request;
    }

    /**
     * R6: today when it lies inside the displayed period (the whole loaded range, whatever part
     * of it is in view), else the middle of the visible part (002a R10 point 3).
     */
    _focusForKind(kind) {
        const today = DateTime.now().startOf("day");
        const period = this.period;
        if (period && today >= period.start && today < period.stop) {
            return today;
        }
        return super._focusForKind(kind);
    }

    /** R8: the sub-columns a pill covers; the lunch rounding applies at half-day precision. */
    _spanOf(record) {
        const span = super._spanOf(record);
        if (!span) {
            return span;
        }
        return this._lunchRounded(record, span);
    }

    _lunchRounded(record, span) {
        const columnUnit = TIMELINE_SCALES[this.scaleId]?.column;
        if (!isHalfDayPrecision(columnUnit, this.parts) || span.to - span.from !== 2) {
            return span;
        }
        const { startField, stopField } = this.config;
        const start = record[startField];
        const stop = record[stopField];
        if (!start || !stop || this.placement.startIsDate || this.placement.stopIsDate) {
            return span;
        }
        const periodStart = this.columns[0].start;
        const periodStop = this.columns.at(-1).stop;
        const from = start < periodStart ? periodStart : start;
        const to = stop > periodStop ? periodStop : stop;
        const day = from.startOf("day");
        // a stop at midnight falls on the next day (R8 rule 1): such a pill is not rounded
        const sameDay = to.hasSame(day, "day");
        // wall-clock minutes, so that a day with a clock change reads right
        const kept = lunchRoundedParts({
            startMinutes: from.hour * 60 + from.minute,
            stopMinutes: to.hour * 60 + to.minute,
            sameDay,
            parts: this.parts,
            columnUnit,
            subColumnsCovered: span.to - span.from,
        });
        if (kept === "first") {
            return { ...span, to: span.from + 1 };
        }
        if (kept === "second") {
            return { ...span, from: span.from + 1 };
        }
        return span;
    }
}
