// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { TimelineRenderer } from "@web_gantt/timeline_renderer";

/**
 * Compact hour label of the enterprise capacity bars: whole hours collapse to
 * `120h`, a fractional remainder stretches to `48h 30m`, and a negative
 * remainder keeps its sign (`-11h 51m`). The float-time look of the shared
 * timeline (`464:00`) is too dense for a row header.
 */
export function compactHours(value) {
    const number = Number(value) || 0;
    const sign = number < 0 ? "-" : "";
    const totalMinutes = Math.round(Math.abs(number) * 60);
    const hours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    return minutes ? `${sign}${hours}h ${minutes}m` : `${sign}${hours}h`;
}

/**
 * Descriptor of one server progress entry (workload versus capacity), shaped
 * the way the row header and total row templates read it.
 */
export function progressEntryOf(entry) {
    const value = Number(entry.value) || 0;
    const maximum = Number(entry.max_value) || 0;
    const hasBar = maximum > 0;
    return {
        label: compactHours(maximum - value),
        over: hasBar && value > maximum,
        hasBar,
        fill: hasBar ? Math.min(value / maximum, 1) * 100 : 0,
        tooltip: hasBar
            ? `${compactHours(value)} / ${compactHours(maximum)} (${Math.round(
                (value / maximum) * 100
            )}%)`
            : null,
        warning: hasBar ? null : entry.warning || null,
    };
}

/**
 * Renderer base of the enterprise timelines: progress entries are formatted
 * with the compact hour labels, and the Total row carries the aggregated
 * capacity bar served under the `__default` key of the progress bars.
 */
export class CapacityBarsRenderer extends TimelineRenderer {
    /** The descriptor of one server progress entry. */
    _formatProgressEntry(entry) {
        return progressEntryOf(entry);
    }

    /** R27 override: the capacity of a row header, in compact hours. */
    _progressOf(row, data) {
        const entry =
            row.fieldName && row.resId !== null && row.resId !== undefined
                ? data.progress[row.fieldName]?.[row.resId]
                : null;
        return entry ? this._formatProgressEntry(entry) : null;
    }

    /** The Total row keeps its count bars and gains the capacity bar. */
    _buildTotal(data, fold) {
        const total = super._buildTotal(data, fold);
        total.progress = this._totalProgressOf(data);
        return total;
    }

    /** The `__default` entry of the first configured progress bar field. */
    _totalProgressOf(data) {
        for (const fieldName of this.props.archInfo.progressBarFields || []) {
            const entry = data.progress?.[fieldName]?.__default;
            if (entry) {
                return this._formatProgressEntry(entry);
            }
        }
        return null;
    }
}