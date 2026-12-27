// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R20/W2, R42: payslip form controller (auto-compute, cog Compute item,
// confirmation dialogs before discarding manual line edits).
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { FormController } from "@web/views/form/form_controller";  // payroll
import { formView } from "@web/views/form/form_view";  // payroll

const WATCH_FIELDS = ["employee_id", "version_id", "date_from", "date_to", "struct_id"];  // payroll
const INPUT_FIELDS = ["input_line_ids"];  // payroll

export class HrPayrollPayslipFormController extends FormController {  // payroll
    setup() {  // payroll
        super.setup();  // payroll
        this._lastKey = null;  // payroll
        this._confirmOpen = false;  // payroll
        this._pendingDiscard = false;  // payroll
    }

    get isDraftPayslip() {  // payroll
        return this.model.root?.data?.state === "draft";  // payroll
    }

    get canComputePayslip() {  // payroll
        const data = this.model.root?.data || {};  // payroll
        return (  // payroll
            data.state === "draft" &&  // payroll
            !data.credit_note &&  // payroll
            Boolean(Array.isArray(data.employee_id) ? data.employee_id[0] : data.employee_id?.id)  // payroll
        );  // payroll
    }

    get hasManualLineEdits() {  // payroll
        const lines = this.model.root?.data?.line_ids || [];  // payroll
        return Boolean(  // payroll
            (lines.records || lines).some((line) => line.data?.manually_modified)  // payroll
        );  // payroll
    }

    _fieldValueKey(data) {  // payroll
        const ids = (value) => (Array.isArray(value) ? value[0] : value?.id || false);  // payroll
        return JSON.stringify([  // payroll
            ids(data.employee_id),  // payroll
            ids(data.version_id),  // payroll
            data.date_from || false,  // payroll
            data.date_to || false,  // payroll
            ids(data.struct_id),  // payroll
        ]);  // payroll
    }

    _computeContext() {  // payroll
        return {  // payroll
            ...(this.model.config.context || {}),  // payroll
            payslip_form_auto_compute: true,  // payroll
            payslip_log_input_changes: true,  // payroll
        };  // payroll
    }

    async _saveAndCompute() {  // payroll
        const context = this._computeContext();  // payroll
        this.model.config.context = context;  // payroll
        const saved = await this.model.root.save({  // payroll
            reload: true,  // payroll
            onError: (error, options) => this.onSaveError(error, options, false),  // payroll
        });  // payroll
        if (saved) {  // payroll
            await this.model.load();  // payroll
        }  // payroll
        return saved;  // payroll
    }

    _confirmRecompute({ onConfirm, onCancel } = {}) {  // payroll
        if (this._confirmOpen) {  // payroll
            return;  // payroll
        }  // payroll
        this._confirmOpen = true;  // payroll
        this.dialogService.add(ConfirmationDialog, {  // payroll
            title: "Recompute Payslip",  // payroll
            body: "This payslip will be recomputed and manual line edits will be discarded. Continue?",  // payroll
            confirmLabel: "Recompute",  // payroll
            cancelLabel: "Discard",  // payroll
            confirm: async () => {  // payroll
                this._confirmOpen = false;  // payroll
                await onConfirm?.();  // payroll
            },  // payroll
            cancel: async () => {  // payroll
                this._confirmOpen = false;  // payroll
                await onCancel?.();  // payroll
            },  // payroll
            dismiss: async () => {  // payroll
                this._confirmOpen = false;  // payroll
                await onCancel?.();  // payroll
            },  // payroll
        });  // payroll
    }

    async onRecordChanged(record, changes) {  // payroll
        await super.onRecordChanged(record, changes);  // payroll
        if (!record?.isRoot || !this.isDraftPayslip || this._confirmOpen) {  // payroll
            return;  // payroll
        }  // payroll
        const data = record.data;  // payroll
        const key = this._fieldValueKey(data);  // payroll
        if (this._lastKey === null) {  // payroll
            this._lastKey = key;  // payroll
        }  // payroll
        const touches = [...WATCH_FIELDS, ...INPUT_FIELDS].some((f) => f in (changes || {}));  // payroll
        if (!touches || this._lastKey === key && !INPUT_FIELDS.some((f) => f in (changes || {}))) {  // payroll
            return;  // payroll
        }  // payroll
        if (this.hasManualLineEdits) {  // payroll
            const previousKey = this._lastKey;  // payroll
            this._confirmRecompute({  // payroll
                onConfirm: async () => {  // payroll
                    this._lastKey = this._fieldValueKey(this.model.root.data);  // payroll
                    await this._saveAndCompute({ logInputs: INPUT_FIELDS.some((f) => f in (changes || {})) });  // payroll
                },  // payroll
                onCancel: async () => {  // payroll
                    await this.model.root.load();  // payroll
                    this._lastKey = previousKey;  // payroll
                },  // payroll
            });  // payroll
        }  // payroll
    }

    async onRecordSaved(record, changes) {  // payroll
        await super.onRecordSaved(record, changes);  // payroll
        this._lastKey = this._fieldValueKey(record.data);  // payroll
    }

    async onRootLoaded() {  // payroll
        await super.onRootLoaded();  // payroll
        const root = this.model.root;  // payroll
        if (!root) {  // payroll
            return;  // payroll
        }  // payroll
        this._lastKey = this._fieldValueKey(root.data);  // payroll
        if (this.canComputePayslip && !root.isDirty()) {  // payroll
            const lines = root.data.line_ids;  // payroll
            const hasLines = Boolean((lines?.records || lines || []).length);  // payroll
            if (!hasLines) {  // payroll
                await this._saveAndCompute();  // payroll
            }  // payroll
        }  // payroll
    }

    getStaticActionMenuItems() {  // payroll
        const items = super.getStaticActionMenuItems();  // payroll
        const payrollItems = {  // payroll
            computePayslip: {  // payroll
                isAvailable: () => this.canComputePayslip,  // payroll
                sequence: 1,  // payroll
                icon: "refresh",  // payroll
                description: "Compute",  // payroll
                callback: () => this.computePayslip(),  // payroll
            },  // payroll
        };  // payroll
        for (const [key, item] of Object.entries(items)) {  // payroll
            if (item.sequence <= 10) {  // payroll
                item.sequence = item.sequence + 10;  // payroll
            }  // payroll
        }  // payroll
        return { ...items, ...payrollItems };  // payroll
    }

    async computePayslip() {  // payroll
        if (!this.canComputePayslip) {  // payroll
            return;  // payroll
        }  // payroll
        if (this.hasManualLineEdits) {  // payroll
            this._confirmRecompute({  // payroll
                onConfirm: async () => {  // payroll
                    await this._saveAndCompute();  // payroll
                },  // payroll
            });  // payroll
            return;  // payroll
        }  // payroll
        await this._saveAndCompute();  // payroll
    }
}

export const hrPayrollPayslipFormView = {  // payroll
    ...formView,  // payroll
    Controller: HrPayrollPayslipFormController,  // payroll
};

registry.category("views").add("hr_payroll_payslip_form", hrPayrollPayslipFormView);  // payroll