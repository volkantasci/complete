// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, onWillUpdateProps, proxy } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { useService } from "@web/core/utils/hooks";  // payroll
import { standardFieldProps } from "@web/views/fields/standard_field_props";  // payroll


export class SalaryRulePicker extends Component {  // payroll
    static template = "hr_payroll.SalaryRulePicker";  // payroll
    static props = { ...standardFieldProps };  // payroll

    setup() {  // payroll
        this.orm = useService("orm");  // payroll
        this.state = proxy({ instructions: "", count: 0 });  // payroll
        this._loadedId = null;  // payroll
        onWillStart(async () => await this._loadInstructions());  // payroll
        onWillUpdateProps(async (nextProps) => {  // payroll
            await this._loadInstructions(nextProps.record);  // payroll
        });  // payroll
    }

    get value() {  // payroll
        return this.props.record.data[this.props.name];  // payroll
    }

    get displayValue() {  // payroll
        const value = this.value;  // payroll
        return Array.isArray(value) ? value[1] || "" : value?.display_name || "";  // payroll
    }

    async _loadInstructions(record = this.props.record) {  // payroll
        const value = record.data[this.props.name];  // payroll
        const ruleId = Array.isArray(value) ? value[0] : value?.id;  // payroll
        if (!ruleId) {  // payroll
            this.state.instructions = "";  // payroll
            this.state.count = 0;  // payroll
            return;  // payroll
        }
        if (this._loadedId === ruleId && this.state.instructions) {  // payroll
            return;  // payroll
        }
        this._loadedId = ruleId;  // payroll
        const rows = await this.orm.searchRead(  // payroll
            "hr.salary.rule",  // payroll
            [["id", "=", ruleId]],  // payroll
            ["user_instructions"],  // payroll
            { limit: 1 }  // payroll
        );  // payroll
        this.state.instructions = rows[0]?.user_instructions || "";  // payroll
        this.state.count = rows.length;  // payroll
    }

    get hasInstructions() {  // payroll
        return Boolean(this.state.instructions && this.state.instructions.replace(/<[^>]*>/g, "").trim());  // payroll
    }

    get plainInstructions() {  // payroll
        const div = document.createElement("div");  // payroll
        div.innerHTML = this.state.instructions || "";  // payroll
        return div.textContent || div.innerText || "";  // payroll
    }

    onOptionHover(ev, option) {  // payroll
        const ruleId = option?._record?.resId;  // payroll
        if (!ruleId) {  // payroll
            return;  // payroll
        }
        this.orm.searchRead(  // payroll
            "hr.salary.rule",  // payroll
            [["id", "=", ruleId]],  // payroll
            ["user_instructions"],  // payroll
            { limit: 1 }  // payroll
        ).then((rows) => {  // payroll
            this.state.instructions = rows[0]?.user_instructions || "";  // payroll
        });  // payroll
    }

    onOptionHoverLeave() {  // payroll
        this._loadInstructions();  // payroll
    }
}

export class SalaryRuleInstructions extends Component {  // payroll
    static template = "hr_payroll.SalaryRuleInstructions";  // payroll
    static props = { ...standardFieldProps };  // payroll

    get plainText() {  // payroll
        const html = this.props.record.data[this.props.name] || "";  // payroll
        const div = document.createElement("div");  // payroll
        div.innerHTML = html;  // payroll
        return div.textContent || div.innerText || "";  // payroll
    }
}

registry.category("fields").add("salary_rule_picker", {  // payroll
    component: SalaryRulePicker,  // payroll
    supportedTypes: ["many2one"],  // payroll
});  // payroll
registry.category("fields").add("salary_rule_instructions", {  // payroll
    component: SalaryRuleInstructions,  // payroll
    supportedTypes: ["html", "text", "char"],  // payroll
});  // payroll
