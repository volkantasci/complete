// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onMounted, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class HrPayrollDashboard extends Component {
    static template = "hr_payroll.HrPayrollDashboard";

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({
            loading: true,
            error: false,
            today: "",
            warnings: [],
            payruns: [],
            months: [],
        });
        onMounted(() => this.loadDashboard());
    }

    async loadDashboard() {
        this.state.loading = true;
        this.state.error = false;
        try {
            const data = await this.orm.call(
                "hr.payroll.warning",
                "get_payroll_dashboard_data",
                []
            );
            this.state.today = data.today || "";
            this.state.warnings = data.warning_cards || [];
            this.state.payruns = data.payruns || [];
            this.state.months = data.months || [];
        } catch (error) {
            this.state.error = String(error && error.message ? error.message : error);
        } finally {
            this.state.loading = false;
        }
    }

    async snoozeWarning(warningId) {
        await this.orm.call("hr.payroll.warning", "action_snooze", [[warningId]]);
        await this.loadDashboard();
    }

    openWarning(warning) {
        if (!warning.records || !warning.records.length) {
            return;
        }
        const record = warning.records[0];
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: record.model,
            res_id: record.id,
            view_mode: "form",
            target: "current",
        });
    }

    openPayrun(payrunId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "hr.payslip.run",
            res_id: payrunId,
            view_mode: "form",
            target: "current",
        });
    }
}

registry.category("actions").add("hr_payroll_dashboard", HrPayrollDashboard);
