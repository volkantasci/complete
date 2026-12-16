// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, proxy, t, useProps } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class GenericPayrollField extends Component {
    static template = "hr_payroll.PayrollFieldValue";

    props = useProps({ ...standardFieldProps });

    get displayValue() {
        const value = this.props.record.data[this.props.name];
        const fieldDef = this.props.record.fields?.[this.props.name];
        if (Array.isArray(value)) {
            return value.length;
        }
        if (value && typeof value === "object") {
            if (value.display_name !== undefined) {
                return value.display_name;
            }
            if (value.id !== undefined) {
                return value.id;
            }
        }
        if (fieldDef?.type === "selection" && Array.isArray(fieldDef.selection)) {
            const found = fieldDef.selection.find(([key]) => key === value);
            if (found) {
                return found[1];
            }
        }
        if ((fieldDef?.type === "monetary" || fieldDef?.type === "float") && typeof value === "number") {
            return value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        }
        if (this.props.type === "binary" && this.props.record.data[this.props.name]) {
            return this.props.record.data.payment_report_filename || "Download";
        }
        return value === false || value === undefined || value === null ? "" : value;
    }
}

export class ActionableWarningsField extends Component {
    static template = "hr_payroll.ActionableWarnings";

    props = useProps({ ...standardFieldProps });

    get issues() {
        const value = this.props.record.data[this.props.name];
        return Array.isArray(value) ? value : [];
    }
}

export class PayrollConfigTimelineField extends GenericPayrollField {
    static template = "hr_payroll.PayrollConfigTimeline";

    get displayValue() {
        const value = this.props.record.data[this.props.name];
        return value && value.display_name ? value.display_name : super.displayValue;
    }
}

export class PayslipShowAllToggle extends Component {
    static template = "hr_payroll.PayslipShowAllToggle";

    props = useProps({
        record: t.object().optional(),
        fieldName: t.string().optional(),
    });

    setup() {
        this.state = proxy({ showAll: false });
    }

    toggle() {
        this.state.showAll = !this.state.showAll;
    }
}

export class UnpaidItemsLink extends Component {
    static template = "hr_payroll.UnpaidItemsLink";

    props = useProps({
        record: t.object().optional(),
        fieldName: t.string().optional(),
    });

}

const FIELD_WIDGETS = {
    payslip_lines_2many: ["one2many"],
    salary_rule_style: ["selection"],
    salary_attachment_2many: ["many2many"],
    payrun_kpi: ["monetary", "float"],
    payrun_binary: ["binary"],
    payslip_summary_figure: ["monetary", "float"],
    many2one_bank_partner: ["many2one"],
    many2one_avatar_employee_payroll: ["many2one"],
    dropdown_selection_badge: ["selection"],
    float_with_suffix: ["float", "monetary"],
    amount_with_rule_unit: ["float", "monetary"],
    input_unit_tile: ["float", "monetary"],
    salary_rule_unit_tile: ["float", "monetary"],
    work_entry_type_tile: ["many2one"],
    formatted_text_preview: ["text", "html", "char"],
    "list.warning_color_badge": ["selection", "integer"],
    whitelisted_radio: ["selection"],
    filterable_radio: ["selection"],
    explanation_tooltip: ["text", "char"],
};

for (const [widgetName, supportedTypes] of Object.entries(FIELD_WIDGETS)) {
    registry.category("fields").add(widgetName, {
        component: GenericPayrollField,
        supportedTypes,
    });
}

registry.category("fields").add("actionable_warnings", {
    component: ActionableWarningsField,
    supportedTypes: ["json", "char", "text"],
});

registry.category("fields").add("payroll_config_timeline", {
    component: PayrollConfigTimelineField,
    supportedTypes: ["many2one"],
});

registry.category("view_widgets").add("payslip_show_all_toggle", {
    component: PayslipShowAllToggle,
});

registry.category("view_widgets").add("unpaid_items_link", {
    component: UnpaidItemsLink,
});
