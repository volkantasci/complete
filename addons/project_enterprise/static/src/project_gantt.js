// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { timelineView } from "@web_gantt/timeline_view";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineModel } from "@web_gantt/timeline_model";
import { TimelineRenderer } from "@web_gantt/timeline_renderer";

/**
 * Project Gantt: projects laid out between their start and expiration dates,
 * grouped by project manager. The popover ships the View Tasks action through
 * its card template; the controller stays on the shared timeline base.
 */
export class ProjectGanttController extends TimelineController {}
export class ProjectGanttModel extends TimelineModel {}
export class ProjectGanttRenderer extends TimelineRenderer {}

export const projectGanttView = {
    ...timelineView,
    Controller: ProjectGanttController,
    Model: ProjectGanttModel,
    Renderer: ProjectGanttRenderer,
};

registry.category("views").add("project_gantt", projectGanttView);