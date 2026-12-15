// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class HrEmployeeChat extends Component {  // chat button widget
    static template = "sale_timesheet_enterprise.HrEmployeeChat";
    props = useProps({
        record: t.object().optional(),
        readonly: t.boolean().optional(),
    });

    setup() {
        this.actionService = useService("action");
    }

    async openChat() {
        const record = this.props.record;
        const employee = record && record.data && record.data.employee_id;
        if (!employee || !employee.resId) {
            return;
        }
        const user = record.data.user_id;
        const userId = user && user.resId;
        if (userId) {
            await this.actionService.doAction({
                type: "ir.actions.client",
                tag: "mail.action_chat_with_user",
                context: { default_user_id: userId },
            });
        } else {
            await this.actionService.doAction({
                type: "ir.actions.act_window",
                res_model: "hr.employee",
                res_id: employee.resId,
                views: [[false, "form"]],
                target: "current",
            });
        }
    }
}

export const hrEmployeeChatWidget = {
    component: HrEmployeeChat,
    extractProps: ({ record }) => ({ record }),
};

registry.category("view_widgets").add("hr_employee_chat", hrEmployeeChatWidget);
