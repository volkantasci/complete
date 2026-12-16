// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";  // payroll
import { calendarView } from "@web/views/calendar/calendar_view";  // payroll
import { formView } from "@web/views/form/form_view";  // payroll
import { kanbanView } from "@web/views/kanban/kanban_view";  // payroll
import { listView } from "@web/views/list/list_view";  // payroll

const PAYROLL_VIEWS = {
    hr_payroll_payslip_list: listView,  // payroll
    payslip_run_list: listView,
    payslip_run_kanban: kanbanView,  // payroll
    hr_payslip_batch_form: formView,  // payroll
    pay_run_calendar: calendarView,  // payroll
    hr_version_payrun_list: listView,  // payroll
    salary_rule_form: formView,
    salary_rule_list: listView,
    hr_salary_rule_list: listView,  // payroll
    hr_salary_rule_preview: listView,  // payroll
    employee_declaration_list: listView,  // payroll
    hr_payroll_employee_list: listView,  // payroll
};

for (const [viewName, viewDefinition] of Object.entries(PAYROLL_VIEWS)) {  // payroll
    registry.category("views").add(viewName, { ...viewDefinition });  // payroll
}
