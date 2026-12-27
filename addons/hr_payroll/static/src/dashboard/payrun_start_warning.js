// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { useService } from "@web/core/utils/hooks";  // payroll

export class PayrunStartWarning extends Component {  // payroll
    static template = "hr_payroll.PayrunStartWarning";  // payroll

    props = useProps({
        action: t.object().optional(),  // payroll
        actionId: t.any().optional(),
        className: t.string().optional(),  // payroll
        updateActionState: t.function().optional(),  // payroll
    });

    setup() {
        this.action = useService("action");  // payroll
        const params = this.props.action?.params || {};  // payroll
        this.state = proxy({
            payrunId: params.payrun_id || false,  // payroll
            warnings: params.warnings || [],  // payroll
        });
    }

    continuePayrun() {
        this.action.doAction({
            type: "ir.actions.act_window",  // payroll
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
            type: "ir.actions.act_window",  // payroll
            res_model: "hr.payslip.run",
            res_id: this.state.payrunId,
            view_mode: "form",
            target: "current",
        });
    }

    openRecordTime(warning) {
        const resModel = warning.res_model || "hr.attendance";
        const resIds = warning.res_ids || (warning.records || []).map((r) => r.id);
        const action = {
            type: "ir.actions.act_window",
            name: warning.button_name || "Record Time",
            res_model: resModel,
            view_mode: "list,form",
            target: "current",
        };
        if (resIds && resIds.length) {
            action.res_id = resIds[0];
            action.domain = [["id", "in", resIds]];
            if (resIds.length > 1) {
                action.view_mode = "list,form";
            }
        } else if (warning.records && warning.records.length) {
            action.res_model = warning.records[0].model;
            action.res_id = warning.records[0].id;
            action.view_mode = "form";
        }
        this.action.doAction(action);
    }

    hasRecordTime(warning) {
        return Boolean(
            warning.button_name === "Record Time" ||
            warning.res_model === "hr.attendance"
        );
    }
}

registry.category("actions").add(  // payroll
    "hr_payroll.payrun_start_warning",  // payroll
    PayrunStartWarning
);