/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { registry as viewRegistry } from "@web/core/registry";
import { TimelineEditor } from "@web_gantt/timeline_editor";
import { TimelineModel } from "@web_gantt/timeline_model";
import { timelineView } from "@web_gantt/timeline_view";

export class RentalScheduleModel extends TimelineModel {
    _request(range, offset) {
        const req = super._request(range, offset);
        req.kwargs.context = {
            ...req.kwargs.context,
            group_by: this.groupBy,
        };
        return req;
    }
}

export class RentalScheduleEditor extends TimelineEditor {
    async applyChange({ kind, resId, values, undo }) {
        if (kind === "copy" || !values || !Object.keys(values).length) {
            return super.applyChange({ kind, resId, values, undo });
        }
        const { model, services } = this;
        const { orm, notification, action } = services;
        const context = model.context;
        return this._queueChange({
            send: () =>
                orm.call(model.resModel, "web_gantt_write", [[resId], values], { context }),
            reloadOnRefusal: true,
            announce: (payload) => {
                const notices = payload?.notifications || [];
                for (const item of notices) {
                    notification.add(item.message, {
                        type: item.type || "info",
                    });
                }
                for (const nextAction of payload?.actions || []) {
                    action.doAction(nextAction);
                }
            },
        });
    }
}

export const rentalScheduleGanttView = {
    ...timelineView,
    Model: RentalScheduleModel,
    Editor: RentalScheduleEditor,
};

viewRegistry.category("views").add("schedule_gantt", rentalScheduleGanttView);
