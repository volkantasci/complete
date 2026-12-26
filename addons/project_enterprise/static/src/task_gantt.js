// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillUnmount, proxy } from "@odoo/owl";
import { usePopover } from "@web/core/popover/popover_hook";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { timelineView, TimelineSearchModel } from "@web_gantt/timeline_view";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineEditor } from "@web_gantt/timeline_editor";
import { TimelineModel } from "@web_gantt/timeline_model";
import { TimelinePopover } from "@web_gantt/timeline_popover";
import { POPOVER_CLOSE_LOCK } from "@web_gantt/timeline_renderer";
import { ProjectTaskGanttControllerMixin } from "./auto_plan_controller_mixin";
import { CapacityBarsRenderer } from "./capacity_bars";
import { HighlightProjectTaskSearchModelBase } from "./highlight_project_task_search_model";
import {
    MilestonesPopover,
} from "./milestones_popover";
import { taskSchedulePrinter } from "./task_schedule_print";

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
 * Task Gantt model: the shared timeline model plus the header markers — the
 * project spans and the milestone deadlines served by `get_all_deadlines`,
 * published under `data.deadlines` so the renderer can pin them to the
 * column headers. One read per model; a failed read leaves them empty.
 */
export class ProjectTaskGanttModel extends TimelineModel {
    setup(params, services) {
        super.setup(params, services);
        this._headerDeadlines = proxy({ milestones: [], projects: [] });
        this._loadHeaderDeadlines();
    }

    async _loadHeaderDeadlines(domain = []) {
        try {
            const options = domain?.length ? { context: { task_domain: domain } } : {};
            const answer = await this.orm.call(
                "project.task",
                "get_all_deadlines",
                [],
                options
            );
            this._headerDeadlines.milestones = answer?.milestones || [];
            this._headerDeadlines.projects = answer?.projects || [];
        } catch {
            // The header markers are decorative: never hold up the timeline for them.
        }
    }

    async load(searchParams = {}) {
        // The header spans follow the task domain the timeline shows.
        await this._loadHeaderDeadlines(searchParams.domain || []);
        return super.load(searchParams);
    }

    _publish() {
        super._publish();
        this._data.deadlines = this._headerDeadlines;
    }
}

/**
 * Footer variant of the task pill popover: Edit and Unschedule side by side.
 * Unschedule returns the task to the unscheduled side panel; the timeline
 * reloads once the popover closes.
 */
export class ProjectTaskGanttPopover extends TimelinePopover {
    static template = "project_enterprise.TaskGanttPopover";

    setup() {
        super.setup();
        this.orm = useService("orm");
    }

    get canUnschedule() {
        return (
            this.canEdit &&
            Boolean(this.props.record?.start) &&
            Boolean(this.props.record?.stop)
        );
    }

    async onUnscheduleClick() {
        await this.orm.call("project.task", "action_unschedule_task", [
            [this.props.record.resId],
        ]);
        this.changed = true;
        this.props.close();
    }
}

/**
 * Task Gantt renderer: marks overlapping pills and closed tasks, dims every
 * record outside the conflict set while the drilldown highlight is active,
 * pins project spans and milestone deadlines to the column headers and gives
 * the popovers their Unschedule footer.
 */
export class ProjectTaskGanttRenderer extends CapacityBarsRenderer {
    static template = "project_enterprise.TaskGanttRenderer";

    setup() {
        super.setup();
        // The pill popover swaps to the enterprise footer variant; the
        // placement options mirror the shared timeline's pill popover.
        this.popover = usePopover(ProjectTaskGanttPopover, {
            position: "bottom",
            onPositioned: (element, { direction }) => {
                const shift = { bottom: 1, top: -1 }[direction];
                if (shift) {
                    element.style.top = `${parseFloat(element.style.top) + shift}px`;
                }
            },
            closeOnClickAway: (target) => !this._isPopoverAnchor(target),
            onClose: () => {
                // only a popover that was really open locks the cells (closing none does not)
                if (this._popoverFor !== null) {
                    this._lockClicks(POPOVER_CLOSE_LOCK, false);
                }
                this._popoverFor = null;
            },
        });
        // The milestone & deadline legend, opened from a column header marker.
        this.markerPopover = usePopover(MilestonesPopover, {
            position: "bottom",
            closeOnClickAway: (target) => !target?.closest?.(".o_pe_header_marker"),
        });
    }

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

    /**
     * Markers drawn in the header of `columnIndex`: the green pin of a
     * project span and the diamond of a milestone deadline landing on the
     * column's date. On the hour scale several columns share one date; only
     * its first column carries the marker.
     */
    columnMarkersOf(columnIndex) {
        const deadlines = this.data?.deadlines;
        const milestones = deadlines?.milestones || [];
        const projects = deadlines?.projects || [];
        if (!milestones.length && !projects.length) {
            return null;
        }
        const firstColumnOfDate = new Map();
        this.data.columns.forEach((column, index) => {
            const isoDate = column.start.toISODate();
            if (!firstColumnOfDate.has(isoDate)) {
                firstColumnOfDate.set(isoDate, index);
            }
        });
        const markersAt = new Map();
        const pinTo = (isoDate, marker) => {
            const column = firstColumnOfDate.get(isoDate);
            if (column === undefined) {
                return;
            }
            if (!markersAt.has(column)) {
                markersAt.set(column, []);
            }
            markersAt.get(column).push(marker);
        };
        for (const milestone of milestones) {
            pinTo(milestone.deadline, {
                key: `milestone-${milestone.id}`,
                kind: "milestone",
                title: `${milestone.name} — ${milestone.deadline}`,
                isReached: Boolean(milestone.is_reached),
                isOverdue: Boolean(milestone.is_exceeded) && !milestone.is_reached,
            });
        }
        for (const project of projects) {
            pinTo(project.date_start, {
                key: `project-${project.id}-start`,
                kind: "project",
                title: `${project.name} — starts ${project.date_start}`,
            });
            if (project.date && project.date !== project.date_start) {
                pinTo(project.date, {
                    key: `project-${project.id}-stop`,
                    kind: "project",
                    title: `${project.name} — ends ${project.date}`,
                });
            }
        }
        return markersAt.get(columnIndex) || null;
    }

    /** Opens the milestone & deadline legend from a column header marker. */
    onHeaderMarkerClick(ev) {
        ev.stopPropagation();
        this.markerPopover.open(ev.currentTarget, { resModel: "project.task" });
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
    static template =
        "project_enterprise.TaskGanttController";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const searchModel = this.env.searchModel;
        if (searchModel?.ensureConflictHighlights) {
            searchModel.ensureConflictHighlights();
        }
        // The cog menu print entry calls the print routine of this controller
        // and checks the live range kind so switching to Day hides Print immediately.
        this._releasePrinter = taskSchedulePrinter.register(
            () => this.onPrintTasks(),
            () => (this.shownRange?.kind || this.model?.data?.scaleId) === "day",
        );
        onWillUnmount(() => this._releasePrinter());
    }

    async setKind(kind) {
        const res = await super.setKind(kind);
        taskSchedulePrinter.notify();
        return res;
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
    Model: ProjectTaskGanttModel,
    Renderer: ProjectTaskGanttRenderer,
    SearchModel: TaskGanttSearchModel,
};

registry.category("views").add("task_gantt", projectTaskGanttView);