// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { is24HourFormat } from "@web/core/l10n/time";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { PlannedDateRangeWithAllocatedHoursField } from "@planning/views/fields/planning_fields";
import {
    CompleteGanttModel,
    CompleteGanttRenderer,
    CompletePlanningGanttController,
    PlanningGanttPopover,
} from "@planning/views/planning_gantt/planning_gantt";
import { CompleteShiftKanbanController } from "@planning/views/planning_views/planning_views";

function formatShortTime(dt) {
    if (!dt || !dt.isValid) {
        return "";
    }
    return is24HourFormat() ? dt.toFormat("HH:mm") : dt.toFormat("h:mm a");
}

function extractM2oName(val) {
    if (!val) {
        return "";
    }
    if (typeof val === "object" && !Array.isArray(val)) {
        return val.display_name || val.name || "";
    }
    if (Array.isArray(val)) {
        return val[1] || "";
    }
    return "";
}

patch(PlannedDateRangeWithAllocatedHoursField.prototype, {
    get breakTimeLabel() {
        const breakTime = Number(this.props.record?.data?.break_time) || 0;
        if (!breakTime) {
            return "";
        }
        const mins = Math.round(breakTime * 60);
        const h = Math.floor(mins / 60);
        const m = mins % 60;
        const label = m === 0 ? `${h}h` : `${h}h ${String(m).padStart(2, "0")}m`;
        return `+ ${label} break`;
    },
});

patch(CompleteGanttModel.prototype, {
    _readSpecification() {
        const spec = super._readSpecification(...arguments);
        if (this.resModel === "planning.slot") {
            spec.partner_id = { fields: { display_name: {} } };
            spec.partner_address = {};
            spec.partner_phone = {};
            spec.priority = {};
            spec.break_time = {};
            spec.break_time_label = {};
            spec.travel_time_in = {};
            spec.state = {};
            if (this.fields && this.fields.worksheet_template_id) {
                spec.worksheet_template_id = { fields: { display_name: {} } };
            }
        }
        return spec;
    },

    _publish() {
        super._publish();
        if (this.resModel === "planning.slot") {
            this._dayTravelById = this._dayTravelById || {};
            this._ensureDayTravelEstimates();
        }
    },

    async _ensureDayTravelEstimates() {
        const data = this._data;
        if (!data || data.scaleId !== "day" || this._travelFetching) {
            return;
        }
        const missing = (data.records || [])
            .filter(
                (rec) =>
                    rec.raw &&
                    rec.raw.partner_id &&
                    !(Number(rec.raw.travel_time_in) > 0) &&
                    this._dayTravelById[String(rec.id)] === undefined
            )
            .map((rec) => rec.id);
        if (!missing.length) {
            return;
        }
        this._travelFetching = true;
        try {
            const estimates = await this.orm.call(
                "planning.slot",
                "get_day_travel_estimates",
                [missing],
                { context: this.context }
            );
            for (const sid of missing) {
                const key = String(sid);
                this._dayTravelById[key] = Number(estimates?.[key] || 0);
            }
            if (!this.disposed) {
                this._publish();
                this.notify();
            }
        } catch {
            for (const sid of missing) {
                this._dayTravelById[String(sid)] = 0;
            }
        } finally {
            this._travelFetching = false;
        }
    },

    getTravelTimeIn(record) {
        const stored = Number(record?.raw?.travel_time_in ?? record?.travel_time_in) || 0;
        if (stored > 0) {
            return stored;
        }
        const cached = this._dayTravelById?.[String(record?.id)];
        return Number(cached) || 0;
    },

    getPriorityLevel(record) {
        return Number(record?.raw?.priority ?? record?.priority) || 0;
    },
});

patch(CompleteGanttRenderer.prototype, {
    pillOf(record, line) {
        const desc = super.pillOf(record, line);
        const raw = record?.raw || {};
        const partnerName = extractM2oName(raw.partner_id);
        if (partnerName) {
            const roleName = extractM2oName(raw.role_id);
            const hasNote = Boolean(raw.name && String(raw.name).trim());
            const notePart = hasNote ? " 💬" : "";
            if (this.data.scaleId === "day") {
                desc.label = roleName
                    ? `${partnerName} - ${roleName}${notePart}`
                    : `${partnerName}${notePart}`;
            } else {
                const sameDay =
                    record.start &&
                    record.stop &&
                    record.start.hasSame(record.stop.minus({ seconds: 1 }), "day");
                if (sameDay) {
                    const timePart = `${formatShortTime(record.start)} - ${formatShortTime(record.stop)}`;
                    desc.label = `${timePart} ${partnerName}${notePart}`;
                } else {
                    desc.label = roleName
                        ? `${partnerName} - ${roleName}${notePart}`
                        : `${partnerName}${notePart}`;
                }
            }
        }
        if (this.data.scaleId === "day" && this.props.model?.getTravelTimeIn) {
            const travelHrs = this.props.model.getTravelTimeIn(record);
            if (travelHrs > 0 && record.span && record.span.from > 0) {
                const parts = this.data.parts || 1;
                const travelUnits = Math.max(0.25, Math.min(travelHrs, 2.5)) * parts;
                const travelFrom = Math.max(0, record.span.from - travelUnits);
                const travelTo = record.span.from;
                if (travelTo > travelFrom) {
                    const colorMatch = (desc.className || "").match(/o_tl_color_\d+/);
                    const colorClass = colorMatch ? colorMatch[0] : "o_tl_color_0";
                    const mins = Math.max(1, Math.round(travelHrs * 60));
                    desc.travelClassName = colorClass;
                    desc.travelStyle = `${this._spanStyle(travelFrom, travelTo, this.data, 0)}; top: ${desc.top + 4}px;`;
                    desc.travelTitle = `Travel time: ${mins} min`;
                }
            }
        }
        return desc;
    },
});

patch(PlanningGanttPopover.prototype, {
    setup() {
        super.setup(...arguments);
        this.actionService = useService("action");
    },

    get _fsRaw() {
        return this.props.record?.raw || {};
    },

    get hasPartner() {
        return Boolean(this._fsRaw.partner_id);
    },

    get canStart() {
        return this._fsRaw.state === "2_published";
    },

    get canComplete() {
        return this._fsRaw.state === "3_in_progress";
    },

    async onNavigateClick() {
        const resId = this.props.record?.resId;
        if (!resId) {
            return;
        }
        const act = await this.orm.call("planning.slot", "action_open_map_navigation", [[resId]], {
            context: this.props.model?.context || {},
        });
        this.props.close();
        if (act && act.url) {
            window.open(act.url, "_blank", "noopener");
        } else if (act && act.type) {
            await this.actionService.doAction(act);
        }
    },

    async onStartClick() {
        const resId = this.props.record?.resId;
        if (!resId) {
            return;
        }
        this.props.close();
        await this.orm.call("planning.slot", "action_sign_in", [[resId]], {
            context: this.props.model?.context || {},
        });
        await this.props.model?.reload();
    },

    async onCompleteClick() {
        const resId = this.props.record?.resId;
        if (!resId) {
            return;
        }
        this.props.close();
        await this.orm.call("planning.slot", "action_complete", [[resId]], {
            context: this.props.model?.context || {},
        });
        await this.props.model?.reload();
    },
});

patch(CompletePlanningGanttController.prototype, {
    async onFieldServiceStart(record) {
        await this.orm.call("planning.slot", "action_sign_in", [[record.resId]], {
            context: this.props.context || {},
        });
        await this.model.load();
    },
    async onFieldServiceComplete(record) {
        await this.orm.call("planning.slot", "action_complete", [[record.resId]], {
            context: this.props.context || {},
        });
        await this.model.load();
    },
});

patch(CompleteShiftKanbanController.prototype, {
    async onFieldServiceSignIn(record) {
        await this.orm.call("planning.slot", "action_sign_in", [[record.resId]], {
            context: record.context,
        });
        await this.model.load();
    },
    async onFieldServiceComplete(record) {
        await this.orm.call("planning.slot", "action_complete", [[record.resId]], {
            context: record.context,
        });
        await this.model.load();
    },
});
