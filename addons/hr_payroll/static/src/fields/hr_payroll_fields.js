// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { formatDate } from "@web/core/l10n/dates";  // payroll
import { useService } from "@web/core/utils/hooks";  // payroll
import { formatMonetary } from "@web/views/fields/formatters";  // payroll
import { standardFieldProps } from "@web/views/fields/standard_field_props";  // payroll

export class GenericPayrollField extends Component {  // payroll
    static template = "hr_payroll.PayrollFieldValue";  // payroll

    props = useProps({ ...standardFieldProps });  // payroll

    get displayValue() {
        const value = this.props.record.data[this.props.name];  // payroll
        const fieldDef = this.props.record.fields?.[this.props.name];  // payroll
        if (Array.isArray(value)) {
            return value.length;
        }
        if (value && typeof value === "object") {  // payroll
            if (value.display_name !== undefined) {  // payroll
                return value.display_name;
            }
            if (value.id !== undefined) {
                return value.id;
            }
        }
        if (fieldDef?.type === "selection" && Array.isArray(fieldDef.selection)) {  // payroll
            const found = fieldDef.selection.find(([key]) => key === value);  // payroll
            if (found) {
                return found[1];
            }
        }
        if ((fieldDef?.type === "monetary" || fieldDef?.type === "float") && typeof value === "number") {  // payroll
            return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });  // payroll
        }
        if (this.props.type === "binary" && this.props.record.data[this.props.name]) {  // payroll
            return this.props.record.data.payment_report_filename || "Download";  // payroll
        }
        return value === false || value === undefined || value === null ? "" : value;  // payroll
    }
}

export class ActionableWarningsField extends Component {  // payroll
    static template = "hr_payroll.ActionableWarnings";  // payroll

    props = useProps({ ...standardFieldProps });  // payroll

    get issues() {
        const value = this.props.record.data[this.props.name];  // payroll
        return Array.isArray(value) ? value : [];  // payroll
    }
}

export class PayrollStatusBadge extends Component {  // payroll
    static template = "hr_payroll.PayrollStatusBadge";  // payroll

    props = useProps({ ...standardFieldProps });  // payroll

    get value() {
        return this.props.record.data[this.props.name];  // payroll
    }

    get label() {
        const fieldDef = this.props.record.fields?.[this.props.name];  // payroll
        const selection = fieldDef?.selection || [];  // payroll
        const found = selection.find(([key]) => key === this.value);  // payroll
        return found ? found[1] : this.value || "";  // payroll
    }

    get badgeClass() {
        return "o_hr_payroll_status_" + (this.value || "unknown");  // payroll
    }
}

export class PayrollConfigTimelineField extends GenericPayrollField {  // payroll
    static template = "hr_payroll.PayrollConfigTimeline";  // payroll

    get displayValue() {
        const value = this.props.record.data[this.props.name];  // payroll
        return value && value.display_name ? value.display_name : super.displayValue;  // payroll
    }
}

export class PayslipHeader extends Component {  // payroll
    static template = "hr_payroll.PayslipHeader";  // payroll

    props = useProps({ record: t.object(), readonly: t.boolean().optional() });  // payroll

    get data() {
        return this.props.record.data;  // payroll
    }

    get employee() {
        return this.data.employee_id || false;  // payroll
    }

    get employeeId() {
        return this.employee ? this.employee.id : false;  // payroll
    }

    get employeeName() {
        return this.employee ? this.employee.display_name : "";  // payroll
    }

    get avatarUrl() {
        return this.employeeId ? `/web/image/hr.employee/${this.employeeId}/avatar_128` : "";  // payroll
    }

    get period() {
        const start = this.data.date_from ? formatDate(this.data.date_from, { format: "MMM d" }) : "";  // payroll
        const stop = this.data.date_to ? formatDate(this.data.date_to, { format: "MMM d" }) : "";  // payroll
        return start && stop ? `${start} \u2192 ${stop}` : start || stop;  // payroll
    }

    get currencyId() {
        return this.data.currency_id ? this.data.currency_id.id : undefined;  // payroll
    }

    get netSalary() {
        return formatMonetary(this.data.net_wage || 0, { currencyId: this.currencyId });  // payroll
    }

    get workedDays() {
        return `${Math.round(this.data.sum_worked_days || 0)} Days`;  // payroll
    }

    get workedHours() {
        return `${Math.round(this.data.sum_worked_hours || 0)}h`;  // payroll
    }
}

export class PayslipTiles extends Component {  // payroll
    static template = "hr_payroll.PayslipTiles";  // payroll

    props = useProps({ record: t.object(), readonly: t.boolean().optional() });  // payroll

    setup() {
        this.action = useService("action");  // payroll
    }

    get data() {
        return this.props.record.data;  // payroll
    }

    get currencyId() {
        return this.data.currency_id ? this.data.currency_id.id : undefined;  // payroll
    }

    get workedDays() {
        const collection = this.data.worked_days_line_ids;  // payroll
        const records = collection?.records || [];  // payroll
        return records.map((line) => {  // payroll
            const name = line.data.name || line.data.work_entry_type_id?.display_name || "";  // payroll
            return {
                id: line.resId,
                name,
                badge: this.badgeFor(name),
                days: this.formatNumber(line.data.number_of_days),  // payroll
                hours: this.formatNumber(line.data.number_of_hours),  // payroll
                amount: formatMonetary(line.data.amount || 0, { currencyId: this.currencyId }),  // payroll
            };
        });
    }

    get inputs() {
        const collection = this.data.input_line_ids;  // payroll
        const records = collection?.records || [];  // payroll
        return records.map((line) => {  // payroll
            const ruleName = line.data.salary_rule_id?.display_name || line.data.name || "";  // payroll
            const custom = line.data.custom_name || "";  // payroll
            return {
                id: line.resId,
                name: ruleName,
                description: custom && custom !== ruleName ? custom : "",  // payroll
                amount: formatMonetary(line.data.amount || 0, { currencyId: this.currencyId }),  // payroll
            };
        });
    }

    get canAddInputs() {
        return Boolean(this.props.record.resId) && this.data.state === "draft";  // payroll
    }

    badgeFor(name) {
        const lower = (name || "").toLowerCase();  // payroll
        if (lower.includes("leave") || lower.includes("time off") || lower.includes("pto")) {  // payroll
            return "PTO";
        }
        const words = (name || "").split(/\s+/).filter(Boolean);  // payroll
        if (!words.length) {
            return "?";
        }
        if (words.length === 1) {
            return words[0].slice(0, 1).toUpperCase();  // payroll
        }
        return words.slice(0, 3).map((word) => word[0].toUpperCase()).join("");  // payroll
    }

    formatNumber(value) {
        const number = Number(value || 0);  // payroll
        return Number.isInteger(number) ? String(number) : number.toFixed(2);  // payroll
    }

    async openAddInputs() {
        if (!this.props.record.resId) {  // payroll
            return;
        }
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: "Create Payslip Inputs",
                res_model: "hr.payslip.input.wizard",
                view_mode: "form",
                target: "new",
                context: { default_payslip_id: this.props.record.resId },
            },
            {
                onClose: () => this.props.record.model.load(),
            }
        );
    }
}

export class PayslipPdfPreview extends Component {  // payroll
    static template = "hr_payroll.PayslipPdfPreview";  // payroll

    props = useProps({ record: t.object(), readonly: t.boolean().optional() });  // payroll

    setup() {
        this.ui = useService("ui");
        this.state = proxy({ collapsed: false });  // payroll
    }

    get visible() {
        return Boolean(
            this.props.record.resId &&
            this.props.record.data.pdf_preview &&  // payroll
            !this.ui.isSmall
        );
    }

    get pdfUrl() {
        return `/print/payslips?list_ids=${this.props.record.resId}`;  // payroll
    }

    toggle() {
        this.state.collapsed = !this.state.collapsed;  // payroll
    }
}

export class PayslipShowAllToggle extends Component {  // payroll
    static template = "hr_payroll.PayslipShowAllToggle";  // payroll

    props = useProps({
        record: t.object().optional(),  // payroll
        fieldName: t.string().optional(),  // payroll
    });

    setup() {
        this.state = proxy({ showAll: false });  // payroll
    }

    toggle() {
        this.state.showAll = !this.state.showAll;  // payroll
    }
}

export class UnpaidItemsLink extends Component {  // payroll
    static template = "hr_payroll.UnpaidItemsLink";  // payroll

    props = useProps({
        record: t.object().optional(),  // payroll
        fieldName: t.string().optional(),  // payroll
    });
}

const FIELD_WIDGETS = {
    payslip_lines_2many: ["one2many"],  // payroll
    salary_rule_style: ["selection"],  // payroll
    salary_attachment_2many: ["many2many"],  // payroll
    payrun_binary: ["binary"],
    many2one_bank_partner: ["many2one"],  // payroll
    float_with_suffix: ["float", "monetary"],  // payroll
    amount_with_rule_unit: ["float", "monetary"],  // payroll
    input_unit_tile: ["float", "monetary"],  // payroll
    salary_rule_unit_tile: ["float", "monetary"],  // payroll
    work_entry_type_tile: ["many2one"],  // payroll
    formatted_text_preview: ["text", "html", "char"],  // payroll
    "list.warning_color_badge": ["selection", "integer"],  // payroll
    whitelisted_radio: ["selection"],  // payroll
    filterable_radio: ["selection"],  // payroll
    explanation_tooltip: ["text", "char"],  // payroll
};

for (const [widgetName, supportedTypes] of Object.entries(FIELD_WIDGETS)) {  // payroll
    registry.category("fields").add(widgetName, {  // payroll
        component: GenericPayrollField,  // payroll
        supportedTypes,
    });
}

const fieldsRegistry = registry.category("fields");  // payroll

fieldsRegistry.add("actionable_warnings", {  // payroll
    component: ActionableWarningsField,  // payroll
    supportedTypes: ["json", "char", "text"],  // payroll
});

fieldsRegistry.add("payroll_config_timeline", {  // payroll
    component: PayrollConfigTimelineField,  // payroll
    supportedTypes: ["many2one"],
});

fieldsRegistry.add("dropdown_selection_badge", {  // payroll
    component: PayrollStatusBadge,  // payroll
    supportedTypes: ["selection"],  // payroll
});

const avatarEmployeeField = fieldsRegistry.get("many2one_avatar_employee");  // payroll
fieldsRegistry.add(
    "many2one_avatar_employee_payroll",  // payroll
    avatarEmployeeField || {
        component: GenericPayrollField,  // payroll
        supportedTypes: ["many2one"],
    }
);

const monetaryField = fieldsRegistry.get("monetary");  // payroll
for (const alias of ["payrun_kpi", "payslip_summary_figure"]) {  // payroll
    fieldsRegistry.add(
        alias,
        monetaryField || {
            component: GenericPayrollField,  // payroll
            supportedTypes: ["monetary", "float"],  // payroll
        }
    );
}

registry.category("view_widgets").add("payslip_show_all_toggle", {  // payroll
    component: PayslipShowAllToggle,  // payroll
});

registry.category("view_widgets").add("unpaid_items_link", {  // payroll
    component: UnpaidItemsLink,
});

registry.category("view_widgets").add("payslip_header", {  // payroll
    component: PayslipHeader,
});

registry.category("view_widgets").add("payslip_tile_grid", {  // payroll
    component: PayslipTiles,
});

registry.category("view_widgets").add("payslip_pdf_preview", {  // payroll
    component: PayslipPdfPreview,
});
