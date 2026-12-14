// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { completeMapView } from "@web_map/map_view";
import { CompleteMapController } from "@web_map/map_controller";

/**
 * Enterprise task Map controller. The pin clustering, optimized routing and
 * the task popups come from Complete's shipped OpenStreetMap engine and the
 * popover templates of the map views; this subclass records the compact flags
 * sent by ``project.project.action_view_tasks`` so the popup rows can adapt
 * (no milestone row when the project hides milestones).
 */
export class ProjectTaskMapController extends CompleteMapController {
    setup(...args) {
        super.setup(...args);
        const flags = this.props.context || {};
        this.compactPopup = Boolean(flags.project_enterprise_map_compact);
        this.noTitlePopup = Boolean(flags.project_enterprise_map_no_title);
    }
}

export const projectTaskMapView = {
    ...completeMapView,
    Controller: ProjectTaskMapController,
};

registry.category("views").add(
    "project_task_map",
    projectTaskMapView,
);