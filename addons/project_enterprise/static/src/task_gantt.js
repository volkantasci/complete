// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { useService } from "@web/core/utils/hooks";
import { registry } from "@web/core/registry";
import { timelineView, TimelineSearchModel } from "@web_gantt/timeline_view";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineEditor } from "@web_gantt/timeline_editor";
import { TimelineModel } from "@web_gantt/timeline_model";
import { TimelineRenderer } from "@web_gantt/timeline_renderer";
import { ProjectTaskGanttControllerMixin } from "./auto_plan_controller_mixin";
import { HighlightProjectTaskSearchModelBase } from "./highlight_project_task_search_model";

/** Gantt search model aware of the enterprise conflict drilldown. */
export class TaskGanttSearchModel extends TimelineSearchModel {}
for (const member of ["_peContext", "conflictHighlightActive"]) {
    Object.defineProperty(
        TaskGanttSearchModel.prototype,
        member,
        Object.getOwnPropertyDescriptor(HighlightProjectTaskSearchModelBase.prototype, member)
    );
}
TaskGanttSearchModel.prototype.ensureConflictHighlights =
    HighlightProjectTaskSearchModelBase.prototype.ensureConflictHighlights;

/**
 * Task Gantt renderer: marks overlapping pills, closed tasks and dims every
 * record outside the conflict set while the drilldown highlight is active.
 */
export class ProjectTaskGanttRenderer extends TimelineRenderer {
    pillOf(record, line) {
        const pill = super.pillOf(record, line);
        const raw = record.raw || {};
        if (raw.planning_overlap) {
            pill.className += " o_pe_pill_overlap";
        }
        if (raw.is_closed) {
            pill.className += " o_pe_pill_closed";
        }
        const searchModel = this.env.searchModel;
        if (searchModel?.conflictHighlightActive) {
            const ids = searchModel.highlightedIds;
            if (ids && !ids.has(record.id)) {
                pill.className += " o_pe_pill_dimmed";
            }
        }
        return pill;
    }
}

/**
 * Task Gantt editor: flags the record dialogs it opens so the enterprise form
 * variant can show its Unschedule action only inside the Gantt modal.
 */
export class ProjectTaskGanttEditor extends TimelineEditor {
    async openRecord(resId) {
        const previousContext = this.model.context;
        this.model.context = { ...previousContext, is_form_gantt: true };
        try {
            return await super.openRecord(resId);
        } finally {
            this.model.context = previousContext;
        }
    }
}

/** Enterprise task Gantt controller: Auto Plan, print and conflict preload. */
export class ProjectTaskGanttController extends TimelineController {
    static template = "project_enterprise.TaskGanttController";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const searchModel = this.env.searchModel;
        if (searchModel?.ensureConflictHighlights) {
            searchModel.ensureConflictHighlights();
        }
    }
}
Object.assign(
    ProjectTaskGanttController.prototype,
    ProjectTaskGanttControllerMixin
);

export const projectTaskGanttView = {
    ...timelineView,
    Controller: ProjectTaskGanttController,
    Editor: ProjectTaskGanttEditor,
    Model: TimelineModel,
    Renderer: ProjectTaskGanttRenderer,
    SearchModel: TaskGanttSearchModel,
};

registry.category("views").add("task_gantt", projectTaskGanttView);