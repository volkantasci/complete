// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onPatched, onWillDestroy, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import {
    formatHhMmSs,
    parseDurationToSeconds,
    writeLastVisitedRecord,
} from "../services/timesheet_timer_service";

export class TimesheetTimerFloatTimeField extends Component {
    static template = "timesheet_grid.TimesheetTimerFloatTimeField";
    props = useProps({
        ...standardFieldProps,
    });

    setup() {
        this.state = proxy({
            editing: false,
            draft: "",
            tickSeconds: 0,
        });
        this._interval = null;
        this._lastVisitedKey = null;

        onMounted(() => {
            this._interval = window.setInterval(() => {
                if (!this.state.editing && this.isRunning) {
                    this.state.tickSeconds += 1;
                }
            }, 1000);
            this._writeVisitedTaskIfChanged();
        });

        onPatched(() => {
            this._writeVisitedTaskIfChanged();
        });

        onWillDestroy(() => {
            if (this._interval) {
                window.clearInterval(this._interval);
            }
        });
    }

    _writeVisitedTaskIfChanged() {
        // R11.1: store the task form's task as the last visited record only when the
        // record changes its identity or its active / timesheets / template flags.
        const record = this.props.record;
        if (!record || record.resModel !== "project.task" || record.isNew) {
            return;
        }
        const data = record.data;
        const flagNames = ["active", "allow_timesheets", "is_template", "has_template_ancestor"];
        if (!flagNames.every((name) => name in data)) {
            // The task form does not load every flag: do not clear or store a guess.
            return;
        }
        const eligible =
            Boolean(data.active) &&
            Boolean(data.allow_timesheets) &&
            !data.is_template &&
            !data.has_template_ancestor;
        const key = [
            record.resId || false,
            Boolean(data.active),
            Boolean(data.allow_timesheets),
            Boolean(data.is_template),
            Boolean(data.has_template_ancestor),
        ].join("|");
        if (key === this._lastVisitedKey) {
            return;
        }
        this._lastVisitedKey = key;
        writeLastVisitedRecord(eligible ? record.resId : null);
    }

    get isRunning() {
        return Boolean(this.props.record && this.props.record.data.is_timer_running);
    }

    get formattedValue() {
        const baseHours = Number(this.props.record.data[this.props.name] || 0);
        const totalSecs = Math.round(baseHours * 3600) + (this.isRunning ? this.state.tickSeconds : 0);
        return formatHhMmSs(totalSecs);
    }

    onFocus(ev) {
        this.state.editing = true;
        this.state.draft = this.formattedValue;
        window.requestAnimationFrame(() => ev.target && ev.target.select());
    }

    onInput(ev) {
        this.state.draft = ev.target.value;
    }

    async onBlur() {
        if (!this.state.editing) {
            return;
        }
        this.state.editing = false;
        try {
            const secs = parseDurationToSeconds(this.state.draft);
            this.state.tickSeconds = 0;
            await this.props.record.update({
                [this.props.name]: Math.round((secs / 3600) * 10000) / 10000,
            });
        } catch {
            // Restore previous formatted value on invalid input
        }
    }
}

registry.category("fields").add("timesheet_timer_float_time", {
    component: TimesheetTimerFloatTimeField,
    supportedTypes: ["float"],
});
