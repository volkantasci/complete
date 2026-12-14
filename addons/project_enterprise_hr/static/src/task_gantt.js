// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import {
    projectTaskGanttView,
    ProjectTaskGanttModel,
    ProjectTaskGanttRenderer,
} from "@project_enterprise/task_gantt";
import { shadeWorkingPeriodGaps, withWorkingPeriods } from "./working_periods";

/**
 * Task Gantt model: the enterprise header markers (project spans and
 * milestone deadlines) plus the HR contract working periods — both answers
 * ride along with the published timeline data.
 */
export class HrTaskGanttModel extends withWorkingPeriods(ProjectTaskGanttModel) {}

/**
 * Task Gantt renderer: the enterprise pill marks, header markers and popover
 * footer on top of the contract day-off shading. A class cannot
 * multiply-inherit the two bases, so the shading hook lands here on top of
 * the enterprise renderer.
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