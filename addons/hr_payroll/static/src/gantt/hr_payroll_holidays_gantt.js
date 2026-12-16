// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { employeeTimelineView } from "@hr_gantt/employee_timeline_view";

export const hrPayrollHolidaysGanttManager = {
    ...employeeTimelineView,
    props: (genericProps, view) => {
        const props = employeeTimelineView.props(genericProps, view);
        return {
            ...props,
            className: [props.className, "o_hr_payroll_time_off_gantt"]
                .filter(Boolean)
                .join(" "),
        };
    },
};

registry.category("views").add(
    "hr_payroll_holidays_gantt_manager",
    hrPayrollHolidaysGanttManager
);
