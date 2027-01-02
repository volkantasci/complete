// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import {
    CompleteTimesheetGridController,
    CompleteTimesheetGridModel,
} from "@timesheet_grid/views/timesheet_grid_view";

/**
 * Timesheets and Timeoff: marks the time off and public holiday days on the
 * timesheet grid so a zero-hour day covered by time off is not read as a
 * missing timesheet.
 *
 * The server method `account.analytic.line.grid_time_offs` answers
 * `{employeeId|'me': {dateIso: {state, name, type}}}` with `state` in
 * approved | requested | holiday. The grid model fetches it for the employee
 * section (or the current user's own grid) and the controller publishes the
 * class on the zero-value cells of those days.
 */
function timeOffState(model, row, col) {
    if (!col || !col.start) {
        return null;
    }
    const extra = model.state.extra || {};
    const timeOffs = extra.timeOffs || {};
    const key = row && row.sectionResId ? String(row.sectionResId) : "me";
    const days = timeOffs[key];
    if (!days) {
        return null;
    }
    const day = String(col.start).slice(0, 10);
    return days[day] || null;
}

patch(CompleteTimesheetGridModel.prototype, {
    async fetchExtraData(params) {
        const extra = await super.fetchExtraData(params);
        const { matrix, sectionField, startDate, endDate, context } = params;
        const isEmployeeSection = Boolean(sectionField && sectionField.name === "employee_id");
        const isMyTimesheets = Boolean(context && context.is_my_timesheets);
        const employeeIds = isEmployeeSection ? (matrix && matrix.section_ids) || [] : [];
        if (!isEmployeeSection && !isMyTimesheets) {
            return extra;
        }
        if (isEmployeeSection && !employeeIds.length) {
            return extra;
        }
        try {
            const callContext = isMyTimesheets
                ? { ...(context || {}), get_current_user_time_off: true }
                : context;
            extra.timeOffs =
                (await this.orm.call(
                    "account.analytic.line",
                    "grid_time_offs",
                    [startDate, endDate, employeeIds],
                    { context: callContext }
                )) || {};
        } catch {
            extra.timeOffs = {};
        }
        return extra;
    },
});

patch(CompleteTimesheetGridController.prototype, {
    getCellMeta(row, colIdx) {
        const meta = super.getCellMeta(row, colIdx);
        const cell = row.cells[colIdx];
        const col = this.model.state.columns[colIdx];
        if (!cell || Math.abs(Number(cell.value || 0)) > 1e-6) {
            return meta;
        }
        const timeOff = timeOffState(this.model, row, col);
        if (!timeOff) {
            return meta;
        }
        const classes = [meta.className || "", "o_grid_time_off"];
        if (timeOff.state === "requested") {
            classes.push("o_grid_time_off_requested");
        } else if (timeOff.state === "holiday") {
            classes.push("o_grid_time_off_holiday");
        }
        return { ...meta, className: classes.filter(Boolean).join(" ") };
    },
});
