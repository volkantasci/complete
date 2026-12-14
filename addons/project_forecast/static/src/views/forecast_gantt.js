// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { timelineView } from "@web_gantt/timeline_view";
import {
    CompleteGanttEditor,
    CompleteGanttModel,
    CompleteGanttRenderer,
    CompletePlanningGanttController,
} from "@planning/views/planning_gantt/planning_gantt";

/**
 * Project Planning Gantt model.
 *
 * Defaults the grouping to the project dimension whenever the action asks
 * for a project-first schedule (context flag ``planning_groupby_project``),
 * while leaving every other behaviour of Complete's Planning Gantt intact.
 */
export class ForecastGanttModel extends CompleteGanttModel {
    async load(searchParams = {}) {
        const context = searchParams.context || {};
        const groupBy = searchParams.groupBy || [];
        if (context.planning_groupby_project && !groupBy.length) {
            searchParams = { ...searchParams, groupBy: ["project_id"] };
        }
        return super.load(searchParams);
    }
}

registry.category("views").add("forecast_gantt", {
    ...timelineView,
    Controller: CompletePlanningGanttController,
    Model: ForecastGanttModel,
    Renderer: CompleteGanttRenderer,
    Editor: CompleteGanttEditor,
});