// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { usePopover } from "@web/core/popover/popover_hook";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { timelineView } from "@web_gantt/timeline_view";
import { TimelineController } from "@web_gantt/timeline_controller";
import { TimelineModel } from "@web_gantt/timeline_model";
import { TimelinePopover } from "@web_gantt/timeline_popover";
import { POPOVER_CLOSE_LOCK } from "@web_gantt/timeline_renderer";
import { CapacityBarsRenderer } from "./capacity_bars";

/**
 * Project Gantt: projects laid out between their start and expiration dates,
 * grouped by project manager. The capacity bars speak the compact hour
 * labels, the popover footer carries the View Tasks action beside Edit, and
 * the controller stays on the shared timeline base.
 */
export class ProjectGanttController extends TimelineController {}
export class ProjectGanttModel extends TimelineModel {}

/**
 * Footer variant of the project pill popover: Edit and View Tasks side by
 * side. View Tasks opens the project's task list through the server action.
 */
export class ProjectGanttPopover extends TimelinePopover {
    static template = "project_enterprise.ProjectGanttPopover";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.action = useService("action");
    }

    async onViewTasksClick() {
        const resId = this.props.record.resId;
        const action = await this.orm.call("project.project", "action_view_tasks", [
            [resId],
        ]);
        this.props.close();
        if (action) {
            await this.action.doAction(action, {
                additionalContext: {
                    active_id: resId,
                    active_ids: [resId],
                    active_model: "project.project",
                },
            });
        }
    }
}

export class ProjectGanttRenderer extends CapacityBarsRenderer {
    static template = "project_enterprise.ProjectGanttRenderer";

    setup() {
        super.setup();
        // The pill popover swaps to the enterprise footer variant; the
        // placement options mirror the shared timeline's pill popover.
        this.popover = usePopover(ProjectGanttPopover, {
            position: "bottom",
            onPositioned: (element, { direction }) => {
                const shift = { bottom: 1, top: -1 }[direction];
                if (shift) {
                    element.style.top = `${parseFloat(element.style.top) + shift}px`;
                }
            },
            closeOnClickAway: (target) => !this._isPopoverAnchor(target),
            onClose: () => {
                if (this._popoverFor !== null) {
                    this._lockClicks(POPOVER_CLOSE_LOCK, false);
                }
                this._popoverFor = null;
            },
        });
    }
}

export const projectGanttView = {
    ...timelineView,
    Controller: ProjectGanttController,
    Model: ProjectGanttModel,
    // The renderer is the only enterprise piece of this view.
    Renderer: ProjectGanttRenderer,
};

registry.category("views").add("project_gantt", projectGanttView);