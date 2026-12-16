// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { registry } from "@web/core/registry";
import { calendarView } from "@web/views/calendar/calendar_view";
import { formView } from "@web/views/form/form_view";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { listView } from "@web/views/list/list_view";

const PAYROLL_VIEWS = {
    hr_payroll_payslip_list: listView,
    payslip_run_list: listView,
    payslip_run_kanban: kanbanView,
    hr_payslip_batch_form: formView,
    pay_run_calendar: calendarView,
    hr_version_payrun_list: listView,
    salary_rule_form: formView,
    salary_rule_list: listView,
    hr_salary_rule_list: listView,
    hr_salary_rule_preview: listView,
    employee_declaration_list: listView,
    hr_payroll_employee_list: listView,
};

for (const [viewName, viewDefinition] of Object.entries(PAYROLL_VIEWS)) {
    registry.category("views").add(viewName, { ...viewDefinition });
}
