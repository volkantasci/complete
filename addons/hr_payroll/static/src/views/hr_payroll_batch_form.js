// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R42/A57: pay-run workspace breadcrumb rename control.
import { onMounted, onWillUnmount, proxy } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { FormController } from "@web/views/form/form_controller";  // payroll
import { formView } from "@web/views/form/form_view";  // payroll

export class HrPayrollBatchFormController extends FormController {  // payroll
    setup() {  // payroll
        super.setup();  // payroll
        this.renameState = proxy({ editing: false, value: "" });  // payroll
        this.env.config.setDisplayName(this.displayName());  // payroll
        this._onKeyDown = (ev) => {  // payroll
            if (!this.renameState.editing) {  // payroll
                return;  // payroll
            }  // payroll
            if (ev.key === "Escape") {  // payroll
                this.cancelRename();  // payroll
            } else if (ev.key === "Enter") {  // payroll
                this.saveRename();  // payroll
            }  // payroll
        };  // payroll
        onMounted(() => document.addEventListener("keydown", this._onKeyDown));  // payroll
        onWillUnmount(() => document.removeEventListener("keydown", this._onKeyDown));  // payroll
    }

    get payrunName() {  // payroll
        return this.model.root?.data?.name || this.displayName();  // payroll
    }

    get isMobileView() {  // payroll
        return Boolean(this.ui?.isSmall);  // payroll
    }

    async startRename() {  // payroll
        if (!this.model.root?.resId) {  // payroll
            return;  // payroll
        }  // payroll
        this.renameState.value = this.payrunName;  // payroll
        this.renameState.editing = true;  // payroll
    }

    cancelRename() {  // payroll
        this.renameState.editing = false;  // payroll
        this.renameState.value = "";  // payroll
    }

    async saveRename() {  // payroll
        const newName = (this.renameState.value || "").trim();  // payroll
        this.renameState.editing = false;  // payroll
        if (!newName || newName === this.payrunName || !this.model.root?.resId) {  // payroll
            return;  // payroll
        }  // payroll
        await this.orm.write("hr.payslip.run", [this.model.root.resId], { name: newName });  // payroll
        await this.model.load();  // payroll
        this.env.config.setDisplayName(newName);  // payroll
        this.env.bus.trigger("PAYROLL_PAYRUN_RENAMED", { id: this.model.root.resId, name: newName });  // payroll
    }

    displayName() {  // payroll
        return this.model.root?.data?.name || super.displayName();  // payroll
    }
}

export const hrPayrollBatchFormView = {  // payroll
    ...formView,  // payroll
    Controller: HrPayrollBatchFormController,  // payroll
};

registry.category("views").add("hr_payslip_batch_form", hrPayrollBatchFormView);  // payroll
