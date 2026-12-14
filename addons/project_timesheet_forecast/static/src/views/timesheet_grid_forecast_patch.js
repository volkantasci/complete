// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { CompleteTimesheetGridModel } from "@timesheet_grid/views/timesheet_grid_view";

const originalFetchExtraData = CompleteTimesheetGridModel.prototype.fetchExtraData;

function buildPart(fieldName, value) {
    if (Array.isArray(value)) {
        return {
            field: fieldName,
            token: String(value[0]),
            value: value[0],
            label: value[1] || "",
            res_id: value[0],
        };
    }
    return { field: fieldName, token: "__none__", value: false, label: "", res_id: null };
}

function rowKeyOf(parts) {
    return parts.map((part) => `${part.field}:${part.token}`).join("|");
}

// A25: My Timesheets carries over published shifts assigned to the current
// user on timesheet-enabled projects overlapping the visible grid window, so
// planned work shows up as italic zero-hour rows ready for inline logging.
CompleteTimesheetGridModel.prototype.fetchExtraData = async function (params) {
    const extra = (await originalFetchExtraData.call(this, params)) || {};
    const { context, rowFields, sectionField, startDate, endDate } = params || {};
    if (!context || !context.is_my_timesheets || !startDate || !endDate) {
        return extra;
    }
    const rowFieldNames = (rowFields || []).map((fieldSpec) => fieldSpec && fieldSpec.name);
    if (!rowFieldNames.length) {
        return extra;
    }

    let shiftRows = [];
    try {
        shiftRows = await this.orm.call(
            "planning.slot",
            "get_timesheet_grid_carryover_shifts",
            [startDate, endDate, rowFieldNames],
            { context },
        );
    } catch {
        // Never break the grid when the shift lookup fails.
        shiftRows = [];
    }

    const carryOverRows = Array.isArray(extra.carryOverRows) ? [...extra.carryOverRows] : [];
    // Merge cleanly: keep one row per project/task combination, whether it
    // came from the shipped previous-week carry-over or from a shift.
    const seenKeys = new Set(carryOverRows.map((co) => rowKeyOf(co.rows || [])));
    for (const shift of shiftRows || []) {
        const parts = rowFieldNames.map((fieldName) => buildPart(fieldName, shift[fieldName]));
        const rowKey = rowKeyOf(parts);
        if (seenKeys.has(rowKey)) {
            continue;
        }
        seenKeys.add(rowKey);
        let section = null;
        if (sectionField && sectionField.name) {
            const sectionValue = shift[sectionField.name];
            if (Array.isArray(sectionValue)) {
                section = {
                    field: sectionField.name,
                    token: String(sectionValue[0]),
                    value: sectionValue[0],
                    label: sectionValue[1] || "",
                    res_id: sectionValue[0],
                };
            }
        }
        carryOverRows.push({ section, rows: parts });
    }
    extra.carryOverRows = carryOverRows;
    return extra;
};