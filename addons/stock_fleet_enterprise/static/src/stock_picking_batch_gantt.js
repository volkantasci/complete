// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { TimelineModel } from "@web_gantt/timeline_model";
import { timelineView } from "@web_gantt/timeline_view";

export class DispatchBatchTimelineModel extends TimelineModel {
    openRecordAction(resId) {
        return this.orm.call(this.resModel, "action_open_batch_from_gantt_view", [[resId]]);
    }
}

export const dispatchBatchGanttView = {
    ...timelineView,
    Model: DispatchBatchTimelineModel,
};

registry.category("views").add("stock_picking_batch_gantt", dispatchBatchGanttView);
