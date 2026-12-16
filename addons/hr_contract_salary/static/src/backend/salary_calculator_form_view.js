// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { Component, onWillStart, proxy, t, useProps } from '@odoo/owl';
import { registry } from '@web/core/registry';
import { useService } from '@web/core/utils/hooks';

const BUDGET_CHOICES = {
    yearly_employer: 'Yearly Employer Cost',
    monthly_gross: 'Monthly Gross',
    monthly_net: 'Monthly Net',
};

export class SalaryCalculatorFormController extends Component {
    static template = 'hr_contract_salary.SalaryCalculatorForm';

    props = useProps({
        action: t.object().optional(),
        actionId: t.any().optional(),
        className: t.string().optional(),
        updateActionState: t.function().optional(),
    });

    setup() {
        this.orm = useService('orm');
        this.action = useService('action');
        this.notification = useService('notification');
        this.state = proxy({
            employees: [],
            structures: [],
            benefits: [],
            salary: 0,
            employeeId: false,
            structureId: false,
            budgetMode: 'yearly_employer',
            scheduleName: '',
            hoursPerWeek: 0,
            currencySymbol: '',
            metrics: {
                gross: 0,
                net: 0,
                benefits: 0,
                employer_cost: 0,
                yearly_benefits: 0,
                yearly_employer_cost: 0,
            },
            loading: true,
        });
        onWillStart(async () => this.loadData());
    }

    get budgetOptions() {
        return Object.entries(BUDGET_CHOICES).map(([value, label]) => ({ value, label }));
    }

    get scheduleLabel() {
        const hours = Number(this.state.hoursPerWeek || 0);
        if (hours) {
            return `${hours} hours/week`;
        }
        return this.state.scheduleName || '';
    }

    async loadData() {
        const data = await this.orm.call('hr.contract.salary.offer', 'get_salary_calculator_data', [], {});
        this.state.employees = data.employees || [];
        this.state.structures = data.structures || [];
        this.state.benefits = data.benefits || [];
        this.state.currencySymbol = data.currency_symbol || '';
        this.state.budgetMode = data.budget_type || 'yearly_employer';
        this.state.metrics = data.metrics || this.state.metrics;
        this.state.loading = false;
        const firstEmployee = this.state.employees[0];
        if (firstEmployee) {
            this.state.employeeId = firstEmployee.id;
            this.state.salary = this.budgetAmountFromMonthly(
                firstEmployee.wage || 0
            );
            this.state.scheduleName = firstEmployee.calendar_name || '';
            this.state.hoursPerWeek = firstEmployee.hours_per_week || 0;
            if (firstEmployee.structure_id) {
                this.state.structureId = firstEmployee.structure_id;
            }
            await this.updateMetrics();
        }
    }

    monthlyFromBudget(amount, mode) {
        const value = Number(amount) || 0;
        return mode === 'yearly_employer' ? value / 12 : value;
    }

    budgetAmountFromMonthly(monthly) {
        const value = Number(monthly) || 0;
        return this.state.budgetMode === 'yearly_employer' ? value * 12 : value;
    }

    async onEmployeeChange(ev) {
        const employeeId = parseInt(ev.target.value, 10) || false;
        this.state.employeeId = employeeId;
        const employee = this.state.employees.find((emp) => emp.id === employeeId);
        if (employee) {
            this.state.salary = this.budgetAmountFromMonthly(employee.wage || 0);
            this.state.scheduleName = employee.calendar_name || '';
            this.state.hoursPerWeek = employee.hours_per_week || 0;
            if (employee.structure_id) {
                this.state.structureId = employee.structure_id;
            }
        }
        await this.updateMetrics();
    }

    async onSalaryChange(ev) {
        const rawValue = String(ev.target.value || '').replace(/,/g, '');
        this.state.salary = parseFloat(rawValue) || 0;
        await this.updateMetrics();
    }

    async onBudgetModeChange(ev) {
        const nextMode = ev.target.value;
        const monthly = this.monthlyFromBudget(
            this.state.salary,
            this.state.budgetMode
        );
        this.state.budgetMode = nextMode;
        this.state.salary = nextMode === 'yearly_employer' ? monthly * 12 : monthly;
        await this.updateMetrics();
    }

    async onStructureChange(ev) {
        this.state.structureId = parseInt(ev.target.value, 10) || false;
        await this.updateMetrics();
    }

    async updateMetrics() {
        this.state.metrics = await this.orm.call(
            'hr.contract.salary.offer',
            'simulate_salary_calculator',
            [],
            {
                employee_id: this.state.employeeId || false,
                salary: parseFloat(this.state.salary) || 0,
                structure_id: Number(this.state.structureId) || false,
                budget_type: this.state.budgetMode,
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

    formatCurrency(value) {
        const symbol = this.state.currencySymbol;
        const amount = this.formatAmount(value);
        return symbol ? `${symbol} ${amount}` : amount;
    }

    onConfigureBenefits() {
        this.notification.add('Configure benefits from the Salary Configurator.', {
            type: 'info',
        });
    }

    async onCopyLink() {
        const link = `${window.location.origin}/salary_package/simulation/offer/`;
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(link);
        }
        this.notification.add('Link copied to clipboard', { type: 'success' });
    }

    onClose() {
        this.action.doAction({ type: 'ir.actions.act_window_close' });
    }
}

registry.category('actions').add('salary_calculator_form_view', SalaryCalculatorFormController);
