// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, computed, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/** Ratio of recorded time over the allocated target up to which the indication stays green. */
export const OVERTIME_SUCCESS_RATIO = 0.8;

/**
 * R16.2 tone of the project/task overtime indication by spent-over-allocated progression:
 * up to four fifths success, below the allocation warning, over the allocation danger.
 *
 * @param {number} targetLeft allocated minus recorded hours (remaining hours)
 * @param {number} workingHours the allocated hours (the target)
 * @returns {string} the Bootstrap text colour class
 */
export function overtimeTone(targetLeft, workingHours) {
    const allocated = Number(workingHours || 0);
    const left = Number(targetLeft || 0);
    if (!(allocated > 0)) {
        return left < 0 ? "text-danger" : "text-success";
    }
    const ratio = (allocated - left) / allocated;
    if (ratio <= OVERTIME_SUCCESS_RATIO) {
        return "text-success";
    }
    if (ratio < 1) {
        return "text-warning";
    }
    return "text-danger";
}

/** Whether the employee section indication is shown (R16.1). */
export function hasEmployeeOvertime(allocationDefined, allocatedHours, workedHours) {
    if (!allocationDefined) {
        return false;
    }
    const diff = Number(workedHours || 0) - Number(allocatedHours || 0);
    return Math.abs(diff) >= 0.01;
}

/**
 * R16.2 reactive overtime props: validates the optional target-left / target-limits-set /
 * working-hours props the grid row field passes and returns them as a computed value without
 * changing the data it received (the unwrapped signal of 005's open question).
 */
export function useTimesheetOvertimeProps() {
    const props = useProps({
        targetLeft: t.number().optional(),
        targetLimitsSet: t.boolean().optional(),
        workingHours: t.number().optional(),
        name: t.string().optional(),
        formatValue: t.function().optional(),
    });
    return computed(() => ({
        targetLeft: props.targetLeft,
        targetLimitsSet: props.targetLimitsSet,
        workingHours: props.workingHours,
        name: props.name,
        formatValue: props.formatValue,
    }));
}

/** Project/task overtime indication (R16.2): allocated minus recorded hours. */
export class TimesheetOvertimeIndication extends Component {
    static template = "timesheet_grid.TimesheetOvertimeIndication";

    setup() {
        this.overtime = useTimesheetOvertimeProps();
    }

    get show() {
        const { targetLeft, targetLimitsSet } = this.overtime();
        return (
            Boolean(targetLimitsSet) &&
            typeof targetLeft === "number" &&
            Number.isFinite(targetLeft) &&
            Math.abs(targetLeft) >= 0.01
        );
    }

    get toneClass() {
        const { targetLeft, workingHours } = this.overtime();
        return overtimeTone(targetLeft, workingHours);
    }

    get text() {
        const { targetLeft, formatValue } = this.overtime();
        const val = Math.round(Number(targetLeft || 0) * 10000) / 10000;
        if (formatValue) {
            return formatValue(val, { signed: true });
        }
        const sign = val > 0 ? "+" : "";
        return `${sign}${val}h`;
    }

    get title() {
        const { name } = this.overtime();
        return name
            ? _t("Difference between allocated and recorded time for %(name)s", { name })
            : _t("Difference between allocated and recorded time");
    }
}
