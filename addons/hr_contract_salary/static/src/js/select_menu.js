// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module **/

import { SelectMenu } from "@web/core/select_menu/select_menu";

/**
 * Enhances a native select element used by the public salary configurator.
 * It keeps the native semantics while exposing a consistent class and a
 * change listener so the SalaryPackage controller can react to selection.
 */
export class HrContractSalarySelectMenu {
    constructor(select, onChange = null) {
        this.select = select;
        this.onChange = onChange;
        this._listener = () => {
            if (this.onChange) {
                this.onChange(this.select.value);
            }
        };
        if (this.select) {
            this.select.classList.add('o_hr_contract_salary_select');
            this.select.addEventListener('change', this._listener);
        }
    }

    get value() {
        return this.select ? this.select.value : '';
    }

    set value(nextValue) {
        if (this.select) {
            this.select.value = nextValue;
        }
    }

    destroy() {
        if (this.select && this._listener) {
            this.select.removeEventListener('change', this._listener);
        }
    }
}

export class HrContractSalarySelectMenuComponent extends SelectMenu {
    static template = "hr_contract_salary.SelectMenu";
}
