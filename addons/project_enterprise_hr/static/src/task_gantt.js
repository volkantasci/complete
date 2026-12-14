// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import {
    projectTaskGanttView,
    ProjectTaskGanttRenderer,
} from "@project_enterprise/task_gantt";
import { WorkingPeriodsTimelineModel, shadeWorkingPeriodGaps } from "./working_periods";

/** Task Gantt model deserializing the HR contract working periods (R7). */
export class HrTaskGanttModel extends WorkingPeriodsTimelineModel {}

/**
 * Task Gantt renderer: the enterprise pill marks on top of the contract
 * day-off shading. A class cannot multiply-inherit the two bases, so the
 * shading hook lands here on top of the enterprise renderer.
 */
export class HrTaskGanttRenderer extends ProjectTaskGanttRenderer {
    _buildRows(data, unavailable, fold) {
        return shadeWorkingPeriodGaps(super._buildRows(data, unavailable, fold), data);
    }
}

export const hrTaskGanttView = {
    ...projectTaskGanttView,
    Model: HrTaskGanttModel,
    Renderer: HrTaskGanttRenderer,
};

registry.category("views").add("task_gantt", hrTaskGanttView, { force: true });