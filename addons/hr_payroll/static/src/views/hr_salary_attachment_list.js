// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R43/A36: Payslip Adjustments list New button opens the multi-employee wizard.
import { registry } from "@web/core/registry";  // payroll
import { listView } from "@web/views/list/list_view";  // payroll
import { ListController } from "@web/views/list/list_controller";  // payroll

export class HrSalaryAttachmentListController extends ListController {  // payroll
    async createRecord(params) {  // payroll
        if (params && params.group) {  // payroll
            return super.createRecord(params);  // payroll
        }  // payroll
        const action = await this.orm.call(  // payroll
            "hr.salary.attachment",  // payroll
            "action_open_generate_wizard",  // payroll
            []  // payroll
        );  // payroll
        if (action) {  // payroll
            this.actionService.doAction(action);  // payroll
        }  // payroll
    }
}

registry.category("views").add("hr_salary_attachment_list", {  // payroll
    ...listView,  // payroll
    Controller: HrSalaryAttachmentListController,  // payroll
});  // payroll
