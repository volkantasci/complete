// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onMounted, onWillDestroy, proxy, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { formatHhMmSs, parseDurationToSeconds } from "../services/timesheet_timer_service";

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

        onMounted(() => {
            this._interval = window.setInterval(() => {
                if (!this.state.editing && this.isRunning) {
                    this.state.tickSeconds += 1;
                }
            }, 1000);
        });

        onWillDestroy(() => {
            if (this._interval) {
                window.clearInterval(this._interval);
            }
        });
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
