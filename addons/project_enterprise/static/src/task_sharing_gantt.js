// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { timelineView } from "@web_gantt/timeline_view";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineModel } from "@web_gantt/timeline_model";
import { TimelineRenderer } from "@web_gantt/timeline_renderer";

/**
 * Read-only timeline of the Project Sharing workspace: portal users follow the
 * planned windows without creating, editing or scheduling anything. The arch
 * itself disables create/edit/plan; the editor stays on the shared base.
 */
export class TaskSharingGanttController extends TimelineController {}
export class TaskSharingGanttModel extends TimelineModel {}
export class TaskSharingGanttRenderer extends TimelineRenderer {}

export const taskSharingGanttView = {
    ...timelineView,
    Controller: TaskSharingGanttController,
    Model: TaskSharingGanttModel,
    // Every piece stays on the shared timeline base.
    Renderer: TaskSharingGanttRenderer,
};

registry.category("views").add("task_sharing_gantt", taskSharingGanttView);