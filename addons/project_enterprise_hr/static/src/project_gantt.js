// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { projectGanttView } from "@project_enterprise/project_gantt";
import {
    WorkingPeriodsTimelineModel,
    WorkingPeriodsTimelineRenderer,
} from "./working_periods";

/** Project Gantt model deserializing the HR contract working periods (R7). */
export class HrProjectGanttModel extends WorkingPeriodsTimelineModel {}

/** Project Gantt renderer: the shared timeline plus the contract day-off shading. */
export class HrProjectGanttRenderer extends WorkingPeriodsTimelineRenderer {}

export const hrProjectGanttView = {
    ...projectGanttView,
    Model: HrProjectGanttModel,
    Renderer: HrProjectGanttRenderer,
};

registry.category("views").add("project_gantt", hrProjectGanttView, { force: true });