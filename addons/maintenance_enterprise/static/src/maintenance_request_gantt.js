// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { TimelineModel } from "@web_gantt/timeline_model";
import { timelineView } from "@web_gantt/timeline_view";

export class MaintenanceRequestGanttModel extends TimelineModel {
    getWriteContext(_resId, values, _kind) {
        const baseCtx = { ...(this.context || {}) };
        if (values && Object.prototype.hasOwnProperty.call(values, "equipment_id")) {
            baseCtx.gantt_reschedule = true;
        }
        return baseCtx;
    }

    _reschedule(ids, data, context = {}) {
        const nextCtx = { ...context };
        if (data && Object.prototype.hasOwnProperty.call(data, "equipment_id")) {
            nextCtx.gantt_reschedule = true;
        }
        return this.orm.write(this.resModel, ids, data, { context: nextCtx });
    }
}

export const maintenanceRequestGanttView = {
    ...timelineView,
    Model: MaintenanceRequestGanttModel,
};

registry.category("views").add("maintenance_request_gantt", maintenanceRequestGanttView);
