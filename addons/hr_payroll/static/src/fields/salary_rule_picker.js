// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R42/A57: salary-rule dropdown widget. It is a real editable many2one over
// hr.salary.rule whose dropdown options show the rule name in bold followed by its
// instructions in muted text (max 24rem). The search preloads user_instructions so
// each option renders both parts without extra round trips; the standard
// "Search more..." option keeps large rule sets usable.
import { Component, useProps } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { computeM2OProps, Many2One } from "@web/views/fields/many2one/many2one";  // payroll
import { buildM2OFieldDescription, extractM2OFieldProps } from "@web/views/fields/many2one/many2one_field";  // payroll
import { many2OneFieldProps } from "@web/views/fields/many2one/many2one_field";  // payroll
import { standardFieldProps } from "@web/views/fields/standard_field_props";  // payroll

export function plainInstructions(html) {  // payroll
    if (!html) {  // payroll
        return "";  // payroll
    }  // payroll
    const div = document.createElement("div");  // payroll
    div.innerHTML = html;  // payroll
    return (div.textContent || div.innerText || "").replace(/\s+/g, " ").trim();  // payroll
}

export class SalaryRulePicker extends Component {  // payroll
    static template = "hr_payroll.SalaryRulePicker";  // payroll
    static components = { Many2One };  // payroll
    props = useProps(many2OneFieldProps);  // payroll

    get m2oProps() {  // payroll
        return {  // payroll
            ...computeM2OProps(this.props),  // payroll
            specification: { user_instructions: {}, name: {}, code: {} },  // payroll
        };  // payroll
    }

    instructionsFor(record) {  // payroll
        return plainInstructions(record?.user_instructions || "");  // payroll
    }
}

export class SalaryRuleInstructions extends Component {  // payroll
    static template = "hr_payroll.SalaryRuleInstructions";  // payroll
    props = useProps(standardFieldProps);  // payroll

    get plainText() {  // payroll
        return plainInstructions(this.props.record.data[this.props.name] || "");  // payroll
    }
}

export const many2OneSalaryRuleField = {  // payroll
    ...buildM2OFieldDescription(SalaryRulePicker),  // payroll
    extractProps(staticInfo, dynamicInfo) {  // payroll
        return {  // payroll
            ...extractM2OFieldProps(staticInfo, dynamicInfo),  // payroll
            canCreate: false,  // payroll
            canCreateEdit: false,  // payroll
            canQuickCreate: false,  // payroll
        };  // payroll
    },  // payroll
    relatedFields: [  // payroll
        { name: "user_instructions", type: "html" },  // payroll
        { name: "name", type: "char" },  // payroll
        { name: "code", type: "char" },  // payroll
    ],  // payroll
};

registry.category("fields").add("salary_rule_picker", many2OneSalaryRuleField);  // payroll
registry.category("fields").add("salary_rule_instructions", {  // payroll
    component: SalaryRuleInstructions,  // payroll
    supportedTypes: ["html", "text", "char"],  // payroll
});
