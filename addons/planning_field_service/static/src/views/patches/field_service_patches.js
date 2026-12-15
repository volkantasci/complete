// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { patch } from "@web/core/utils/patch";
import { PlannedDateRangeWithAllocatedHoursField } from "@planning/views/fields/planning_fields";
import { CompleteGanttModel } from "@planning/views/planning_gantt/planning_gantt";
import { CompletePlanningGanttController } from "@planning/views/planning_gantt/planning_gantt";
import { CompleteShiftKanbanController } from "@planning/views/planning_views/planning_views";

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
    getTravelTimeIn(record) {
        return Number(record?.travel_time_in) || 0;
    },
    getPriorityLevel(record) {
        return Number(record?.priority) || 0;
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
