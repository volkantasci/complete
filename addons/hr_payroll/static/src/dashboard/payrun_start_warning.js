// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class PayrunStartWarning extends Component {
    static template = "hr_payroll.PayrunStartWarning";

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.action = useService("action");
        const params = this.props.action?.params || {};
        this.state = proxy({
            payrunId: params.payrun_id || false,
            warnings: params.warnings || [],
        });
    }

    continuePayrun() {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.payslip.run",
            res_id: this.state.payrunId,
            view_mode: "form",
            target: "current",
        });
    }

    openWarning(warning) {
        if (!this.state.payrunId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.payslip.run",
            res_id: this.state.payrunId,
            view_mode: "form",
            target: "current",
        });
    }
}

registry.category("actions").add(
    "hr_payroll.payrun_start_warning",
    PayrunStartWarning
);
