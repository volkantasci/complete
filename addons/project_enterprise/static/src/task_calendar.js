// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { onWillUnmount } from "@odoo/owl";
import { unique } from "@web/core/utils/arrays";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import * as projectTaskCalendarNamespace from "@project/views/project_task_calendar/project_task_calendar_view";
import {
    ProjectTaskCalendarController,
} from "@project/views/project_task_calendar/project_task_calendar_controller";
import {
    ProjectTaskCalendarModel,
} from "@project/views/project_task_calendar/project_task_calendar_model";
import { taskSchedulePrinter } from "./task_schedule_print";

/**
 * Task calendar bound to the planned window: events run from the computed
 * calendar start (planned start falling back on the deadline) to the deadline.
 */
export class ProjectEnterpriseTaskCalendarModel
    extends ProjectTaskCalendarModel {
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

/**
 * Task calendar controller: hands the visible range to the schedule printout.
 * The cog menu entry calls `onPrintTasks`, which asks the server for the
 * landscape PDF of the range — the day scale falls back on the month grid —
 * and warns when no task falls inside it.
 */
export class ProjectEnterpriseTaskCalendarController
    extends ProjectTaskCalendarController {
    setup() {
        super.setup();
        this.notification = useService("notification");
        this._releasePrinter = taskSchedulePrinter.register(
            () => this.onPrintTasks(),
            () => this.model?.scale === "day",
        );
        onWillUnmount(() => this._releasePrinter());
    }

    async setScale(scale) {
        const res = super.setScale ? await super.setScale(scale) : undefined;
        taskSchedulePrinter.notify();
        return res;
    }

    async onPrintTasks() {
        const { rangeStart, rangeEnd, scale } = this.model;
        if (!rangeStart || !rangeEnd) {
            return;
        }
        const printableScale = scale === "week" ? "week" : "month";
        const action = await this.orm.call("project.task", "action_print_tasks", [
            rangeStart.toUTC().toFormat("yyyy-MM-dd HH:mm:ss"),
            rangeEnd.toUTC().toFormat("yyyy-MM-dd HH:mm:ss"),
            printableScale,
        ]);
        if (action) {
            await this.action.doAction(action);
        } else {
            this.notification.add(
                _t("No scheduled task falls in the printed range."),
                { type: "warning" }
            );
        }
    }
}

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