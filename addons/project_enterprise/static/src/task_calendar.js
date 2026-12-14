// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { unique } from "@web/core/utils/arrays";
import { registry } from "@web/core/registry";
import * as projectTaskCalendarNamespace from "@project/views/project_task_calendar/project_task_calendar_view";
import { ProjectTaskCalendarController } from "@project/views/project_task_calendar/project_task_calendar_controller";
import { ProjectTaskCalendarModel } from "@project/views/project_task_calendar/project_task_calendar_model";

/**
 * Task calendar bound to the planned window: events run from the computed
 * calendar start (planned start falling back on the deadline) to the deadline.
 */
export class ProjectEnterpriseTaskCalendarModel extends ProjectTaskCalendarModel {
    setup(params, services) {
        params.fieldNames = unique(
            (params.fieldNames || []).concat([
                "planned_date_begin",
                "planned_date_start",
                "date_deadline",
            ])
        );
        super.setup(params, services);
        const mapping = this.meta?.fieldMapping;
        if (mapping) {
            mapping.date_start = "planned_date_start";
            mapping.date_stop = "date_deadline";
        }
    }
}

export class ProjectEnterpriseTaskCalendarController extends ProjectTaskCalendarController {}

const baseCalendarView =
    projectTaskCalendarNamespace.projectTaskCalendarView ||
    projectTaskCalendarNamespace.default ||
    {};

export const projectEnterpriseTaskCalendarView = {
    ...baseCalendarView,
    Controller: ProjectEnterpriseTaskCalendarController,
    Model: ProjectEnterpriseTaskCalendarModel,
};

registry.category("views").add(
    "project_enterprise_task_calendar",
    projectEnterpriseTaskCalendarView
);