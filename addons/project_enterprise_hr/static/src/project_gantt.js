// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import {
    projectGanttView,
    ProjectGanttRenderer,
} from "@project_enterprise/project_gantt";
import { shadeWorkingPeriodGaps, WorkingPeriodsTimelineModel } from "./working_periods";

/** Project Gantt model deserializing the HR contract working periods (R7). */
export class HrProjectGanttModel extends WorkingPeriodsTimelineModel {}

/**
 * Project Gantt renderer: the enterprise capacity bars and popover footer on
 * top of the contract day-off shading.
 */
export class HrProjectGanttRenderer extends ProjectGanttRenderer {
    _buildRows(data, unavailable, fold) {
        return shadeWorkingPeriodGaps(super._buildRows(data, unavailable, fold), data);
    }
}

export const hrProjectGanttView = {
    ...projectGanttView,
    Model: HrProjectGanttModel,
    Renderer: HrProjectGanttRenderer,
};

registry.category("views").add("project_gantt", hrProjectGanttView, { force: true });