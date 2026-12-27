// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R42/A57: pay-run workspace breadcrumb rename controller. It registers a reactive
// rename host in the shared payrunRenameStore so the patched breadcrumb
// (payrun_rename.js / payrun_rename.xml) renders the pencil and the inline input.
// Enter or blur saves a non-empty changed name, Escape cancels.
import { onMounted, onWillUnmount, proxy } from "@odoo/owl";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { FormController } from "@web/views/form/form_controller";  // payroll
import { formView } from "@web/views/form/form_view";  // payroll
import { payrunRenameStore } from "./payrun_rename";  // payroll

export class HrPayrollBatchFormController extends FormController {  // payroll
    setup() {  // payroll
        super.setup();  // payroll
        this._renameHost = proxy({  // payroll
            editing: false,  // payroll
            value: "",  // payroll
            name: "",  // payroll
            startRename: () => this.startRename(),  // payroll
            setValue: (value) => this._setRenameValue(value),  // payroll
            cancelRename: () => this.cancelRename(),  // payroll
            saveRename: () => this.saveRename(),  // payroll
        });  // payroll
        onMounted(() => {  // payroll
            this._renameHost.name = this.payrunName;  // payroll
            payrunRenameStore.host = this._renameHost;  // payroll
        });  // payroll
        onWillUnmount(() => {  // payroll
            if (payrunRenameStore.host === this._renameHost) {  // payroll
                payrunRenameStore.host = null;  // payroll
            }  // payroll
        });  // payroll
    }

    get payrunName() {  // payroll
        return this.model.root?.data?.name || this.displayName();  // payroll
    }

    _setRenameValue(value) {  // payroll
        this._renameHost.value = value || "";  // payroll
    }

    async startRename() {  // payroll
        if (!this.model.root?.resId || this._renameHost.editing) {  // payroll
            return;  // payroll
        }  // payroll
        this._renameHost.name = this.payrunName;  // payroll
        this._renameHost.value = this.payrunName;  // payroll
        this._renameHost.editing = true;  // payroll
        this._focusRenameInput(20);  // payroll
    }

    _focusRenameInput(remaining) {  // payroll
        // The breadcrumb input is rendered asynchronously after the edit flag flips.
        const input = document.querySelector(  // payroll
            ".o_last_breadcrumb_item .o_hr_payroll_payrun_rename_input"  // payroll
        );  // payroll
        if (input) {  // payroll
            input.focus();  // payroll
            input.select();  // payroll
            return;  // payroll
        }  // payroll
        if (remaining > 0) {  // payroll
            requestAnimationFrame(() => this._focusRenameInput(remaining - 1));  // payroll
        }  // payroll
    }

    cancelRename() {  // payroll
        this._renameHost.editing = false;  // payroll
        this._renameHost.value = "";  // payroll
    }

    async saveRename() {  // payroll
        if (!this._renameHost.editing) {  // payroll
            return;  // payroll
        }  // payroll
        const newName = (this._renameHost.value || "").trim();  // payroll
        const currentName = this.payrunName;  // payroll
        this._renameHost.editing = false;  // payroll
        this._renameHost.value = "";  // payroll
        if (!newName || newName === currentName || !this.model.root?.resId) {  // payroll
            return;  // payroll
        }  // payroll
        await this.orm.write("hr.payslip.run", [this.model.root.resId], { name: newName });  // payroll
        await this.model.load();  // payroll
        this._renameHost.name = newName;  // payroll
        this.env.config.setDisplayName(newName);  // payroll
        this.env.bus?.trigger("PAYROLL_PAYRUN_RENAMED", { id: this.model.root.resId, name: newName });  // payroll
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
