// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { TimelineModel } from "@web_gantt/timeline_model";
import { timelineView } from "@web_gantt/timeline_view";

const VIEW_REGISTRY_KEY = "maintenance_request_gantt";
const GUARDED_FIELD = "equipment_id";

function attachRescheduleFlag(sourceCtx, payload) {
    const updated = { ...(sourceCtx || {}) };
    if (payload && Object.hasOwn(payload, GUARDED_FIELD)) {
        updated.gantt_reschedule = true;
    }
    return updated;
}

export class MaintenanceRequestGanttModel extends TimelineModel {
    getWriteContext(_resId, values, _kind) {
        return attachRescheduleFlag(this.context, values);
    }

    _reschedule(ids, data, context = {}) {
        const writeCtx = attachRescheduleFlag(context, data);
        return this.orm.write(this.resModel, ids, data, { context: writeCtx });
    }
}

export const equipmentTimelineDescriptor = Object.assign({}, timelineView, {
    Model: MaintenanceRequestGanttModel,
});

registry.category("views").add(VIEW_REGISTRY_KEY, equipmentTimelineDescriptor);
