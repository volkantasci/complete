// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onMounted, proxy, t, useProps } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { useService } from "@web/core/utils/hooks";  // payroll

export class HrPayrollDashboard extends Component {  // payroll
    static template = "hr_payroll.HrPayrollDashboard";  // payroll

    props = useProps({
        action: t.object().optional(),  // payroll
        actionId: t.any().optional(),
        className: t.string().optional(),  // payroll
        updateActionState: t.function().optional(),  // payroll
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");  // payroll
        this.state = proxy({
            loading: true,
            error: false,
            today: "",
            anchorStart: "",
            anchorToday: "Today",
            anchorEnd: "",
            warnings: [],
            payruns: [],
            months: [],
        });
        onMounted(() => this.loadDashboard());  // payroll
    }

    async loadDashboard() {
        this.state.loading = true;
        this.state.error = false;
        try {
            const data = await this.orm.call(  // payroll
                "hr.payroll.warning",
                "get_payroll_dashboard_data",
                []
            );
            this.state.today = data.today || "";  // payroll
            this.state.anchorStart = data.anchor_start || "";  // payroll
            this.state.anchorToday = data.anchor_today || "Today";  // payroll
            this.state.anchorEnd = data.anchor_end || "";  // payroll
            this.state.warnings = data.warning_cards || [];  // payroll
            this.state.payruns = data.payruns || [];  // payroll
            this.state.months = data.months || [];  // payroll
        } catch (error) {
            this.state.error = String(error && error.message ? error.message : error);  // payroll
        } finally {
            this.state.loading = false;
        }
    }

    openWarning(warning) {
        if (warning.button_action_id) {  // payroll
            this.action.doAction(warning.button_action_id);  // payroll
            return;  // payroll
        }
        if (!warning.records || !warning.records.length) {  // payroll
            return;
        }
        const record = warning.records[0];  // payroll
        this.action.doAction({
            type: "ir.actions.act_window",  // payroll
            res_model: record.model,
            res_id: record.id,
            view_mode: "form",
            target: "current",
        });
    }

    async resetRecords(warning) {
        if (!warning.records || !warning.records.length) {
            return;
        }
        const record = warning.records[0];
        let model = record.model;
        let method = "action_reset_rule";
        if (model === "hr.rule.parameter") {
            method = "action_reset_rule_parameter";
        } else if (model === "hr.work.entry.type") {
            method = "action_reset_work_entry_type";
        }
        await this.orm.call(model, method, [warning.records.map((r) => r.id)]);
        await this.loadDashboard();
    }

    canResetWarning(warning) {
        return (
            warning.records &&
            warning.records.length &&
            ["hr.salary.rule", "hr.rule.parameter", "hr.work.entry.type"].includes(
                warning.records[0].model
            )
        );
    }

    async openPayrun(payrunId) {
        const action = await this.orm.call(  // payroll
            "hr.payslip.run",
            "action_open_payrun_workspace",  // payroll
            [[payrunId]]
        );
        if (action) {
            this.action.doAction(action);
        }
    }

    openCustomizeLayout() {
        this.action.doAction({
            type: "ir.actions.act_window",  // payroll
            name: "Payslip Layout",
            res_model: "hr.payroll.structure",  // payroll
            view_mode: "list,form",
            target: "current",
        });
    }
}

registry.category("actions").add("hr_payroll_dashboard", HrPayrollDashboard);  // payroll