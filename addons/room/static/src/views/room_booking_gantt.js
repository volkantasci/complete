/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */
import { ActionHelper } from "@web/views/action_helper";
import { registry as viewRegistry } from "@web/core/registry";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineModel } from "@web_gantt/timeline_model";
import { TimelineRenderer } from "@web_gantt/timeline_renderer";
import { timelineView } from "@web_gantt/timeline_view";

const { DateTime } = luxon;

export class RoomBookingGanttModel extends TimelineModel {
    async load(searchParams = {}) {
        const mergedContext = {
            ...(searchParams.context || {}),
            room_booking_gantt_show_all_rooms: true,
        };
        return super.load({ ...searchParams, context: mergedContext });
    }
}

export class RoomBookingGanttRenderer extends TimelineRenderer {
    static components = {
        ...TimelineRenderer.components,
        ActionHelper,
    };

    get layout() {
        const base = super.layout;
        if (!this.props.model.data.records.length && this.props.noContentHelp) {
            return { ...base, isSample: true };
        }
        return base;
    }
}

export class RoomBookingGanttController extends TimelineController {
    _createForNew() {
        const renderer = this.selection.renderer;
        const block =
            renderer?.isMultiSelect && this.selection.state.cellCount
                ? renderer.firstBlock()
                : null;
        if (block) {
            return super._createForNew();
        }
        const now = DateTime.now().set({ second: 0, millisecond: 0 });
        return this.editor.createFor({
            period: { start: now, stop: now.plus({ hours: 1 }) },
        });
    }
}

export const roomBookingGanttView = {
    ...timelineView,
    Controller: RoomBookingGanttController,
    Model: RoomBookingGanttModel,
    Renderer: RoomBookingGanttRenderer,
};

viewRegistry.category("views").add("room_booking_gantt", roomBookingGanttView);
