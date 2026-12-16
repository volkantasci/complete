// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { Component, onWillStart, t, useProps, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SalaryCalculatorFormController extends Component {
    static template = "hr_contract_salary.SalaryCalculatorForm";

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            employees: [],
            structures: [],
            benefits: [],
            salary: 0,
            employeeId: false,
            structureId: false,
            metrics: {
                gross: 0,
                net: 0,
                benefits: 0,
                employer_cost: 0,
                yearly_employer_cost: 0,
            },
            loading: true,
        });
        onWillStart(async () => this.loadData());
    }

    async loadData() {
        const data = await this.orm.call(
            "hr.contract.salary.offer",
            "get_salary_calculator_data",
            [],
            {}
        );
        this.state.employees = data.employees || [];
        this.state.structures = data.structures || [];
        this.state.benefits = data.benefits || [];
        this.state.metrics = data.metrics || this.state.metrics;
        this.state.loading = false;
    }

    async onEmployeeChange(ev) {
        const employeeId = parseInt(ev.target.value, 10) || false;
        this.state.employeeId = employeeId;
        const employee = this.state.employees.find((emp) => emp.id === employeeId);
        if (employee) {
            this.state.salary = employee.wage || 0;
        }
        await this.updateMetrics();
    }

    onSalaryInput(ev) {
        this.state.salary = parseFloat(ev.target.value) || 0;
    }

    async updateMetrics() {
        this.state.metrics = await this.orm.call(
            "hr.contract.salary.offer",
            "simulate_salary_calculator",
            [],
            {
                employee_id: this.state.employeeId || false,
                salary: parseFloat(this.state.salary) || 0,
                structure_id: this.state.structureId || false,
            }
        );
    }

    formatAmount(value) {
        const number = Number(value) || 0;
        return number.toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }

    onConfigureBenefits() {
        this.notification.add("Configure benefits from the Salary Configurator.", {
            type: "info",
        });
    }

    async onCopyLink() {
        const link = `${window.location.origin}/salary_package/simulation/offer/`;
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(link);
        }
        this.notification.add("Link copied to clipboard", { type: "success" });
    }

    onClose() {
        this.action.doAction({ type: "ir.actions.act_window_close" });
    }
}

registry.category("actions").add("salary_calculator_form_view", SalaryCalculatorFormController);
