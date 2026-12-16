// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";  // payroll

const timeOffLeaveView = registry  // payroll
    .category("views")
    .get("hr_holidays_gantt_manager_hr_leave");  // payroll

export const hrPayrollHolidaysGanttManager = {  // payroll
    ...timeOffLeaveView,
    props: (genericProps, view) => {  // payroll
        const props = timeOffLeaveView.props(genericProps, view);  // payroll
        return {
            ...props,
            className: [props.className, "o_hr_payroll_time_off_gantt"]  // payroll
                .filter(Boolean)
                .join(" "),
        };
    },
};

registry.category("views").add(  // payroll
    "hr_payroll_holidays_gantt_manager",  // payroll
    hrPayrollHolidaysGanttManager
);
