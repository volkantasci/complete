// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import * as gridModelLib from "@web_grid/grid_model";
import { localization } from "@web/core/l10n/localization";

/**
 * Grid model for the analytic reporting grid.
 *
 * The yearly range does not stick to the calendar year: its columns span the
 * company's fiscal year. The server exposes `grid_compute_year_range` which
 * resolves the fiscal-year window covering the anchor date; this model turns
 * that window into one monthly column per month of the fiscal year.
 */
export class CompleteAnalyticGridModel extends gridModelLib.GridModel {
    async resolveDateColumns(anchorIso, range, showWeekends) {
        if (range.span === "year" && range.step === "month") {
            const { date_from, date_to } = await this.orm.call(
                this.resModel,
                "grid_compute_year_range",
                [anchorIso],
                { context: this.state.context }
            );
            const today = gridModelLib.isoToday();
            const locale = (localization.code || "en-US").replace("_", "-");
            const monthYearFmt = new Intl.DateTimeFormat(locale, {
                month: "long",
                year: "numeric",
                timeZone: "UTC",
            });
            const startDt = gridModelLib.parseIsoDate(date_from);
            const endDt = gridModelLib.parseIsoDate(date_to);
            const cols = [];
            const cursor = new Date(Date.UTC(startDt.getUTCFullYear(), startDt.getUTCMonth(), 1));
            while (cursor.getTime() <= endDt.getTime()) {
                const mStart = new Date(cursor.getTime());
                const mEnd = new Date(Date.UTC(cursor.getUTCFullYear(), cursor.getUTCMonth() + 1, 0));
                const start = gridModelLib.formatIsoDate(mStart);
                const end = gridModelLib.formatIsoDate(mEnd);
                const key = `${mStart.getUTCFullYear()}-${String(mStart.getUTCMonth() + 1).padStart(2, "0")}`;
                cols.push({
                    key,
                    start,
                    end,
                    line1: monthYearFmt.format(mStart),
                    line2: "",
                    title: monthYearFmt.format(mStart),
                    isToday: today >= start && today <= end,
                    isPastOrToday: start <= today,
                    isWeekend: false,
                });
                cursor.setUTCMonth(cursor.getUTCMonth() + 1);
            }
            return { startIso: date_from, endIso: date_to, columns: cols, allColumns: cols };
        }
        return await super.resolveDateColumns(anchorIso, range, showWeekends);
    }

    getActiveGrouping(rawGroupBy = []) {
        const res = super.getActiveGrouping(rawGroupBy);
        // Without an explicit section in the arch, promote the first row
        // field to a section so wide groupings keep a stable left rail.
        if (!res.sectionField && res.rowFields.length > 1) {
            return { sectionField: res.rowFields[0], rowFields: res.rowFields.slice(1) };
        }
        return res;
    }
}