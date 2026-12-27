// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R20/W2, R42: payslip form controller (auto-compute on employee/version/period/
// input/worked-days changes, confirmation before discarding manual line edits,
// cog-menu Compute item).
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { FormController } from "@web/views/form/form_controller";  // payroll
import { formView } from "@web/views/form/form_view";  // payroll

const KEY_FIELDS = ["employee_id", "version_id", "struct_id", "date_from", "date_to"];  // payroll
const PERIOD_FIELDS = ["date_from", "date_to"];  // payroll
const INPUT_FIELDS = ["input_line_ids"];  // payroll
const WORKED_DAYS_FIELDS = ["worked_days_line_ids"];  // payroll
const LINE_FIELDS = ["line_ids"];  // payroll

export class HrPayrollPayslipFormController extends FormController {  // payroll
    setup() {  // payroll
        super.setup();  // payroll
        this._lastKey = null;  // payroll
        this._savedKey = null;  // payroll
        this._confirmOpen = false;  // payroll
        this._pendingSave = Promise.resolve();  // payroll
        this._autoComputing = false;  // payroll
    }

    get rootData() {  // payroll
        return this.model.root?.data || {};  // payroll
    }

    _idOf(value) {  // payroll
        return Array.isArray(value) ? value[0] : value?.id || false;  // payroll
    }

    get hasEmployee() {  // payroll
        return Boolean(this._idOf(this.rootData.employee_id));  // payroll
    }

    get isDraftPayslip() {  // payroll
        return this.rootData.state === "draft";  // payroll
    }

    get canComputePayslip() {  // payroll
        return this.isDraftPayslip && !this.rootData.credit_note && this.hasEmployee;  // payroll
    }

    get hasManualLineEdits() {  // payroll
        const lines = this.rootData.line_ids || [];  // payroll
        return Boolean(  // payroll
            (lines.records || lines).some((line) => line.data?.manually_modified)  // payroll
        );  // payroll
    }

    get hasSavedLines() {  // payroll
        const lines = this.rootData.line_ids || [];  // payroll
        return Boolean((lines.records || lines).length);  // payroll
    }

    _fieldValueKey(data) {  // payroll
        return JSON.stringify([  // payroll
            this._idOf(data.employee_id),  // payroll
            this._idOf(data.version_id),  // payroll
            data.date_from || false,  // payroll
            data.date_to || false,  // payroll
            this._idOf(data.struct_id),  // payroll
        ]);  // payroll
    }

    _contextWithFlags({ logInputs = false } = {}) {  // payroll
        return {  // payroll
            ...(this.model.config.context || {}),  // payroll
            payslip_form_auto_compute: true,  // payroll
            payslip_log_input_changes: Boolean(logInputs),  // payroll
        };  // payroll
    }

    _setModelContext(context) {  // payroll
        this.model.config.context = { ...this.model.config.context, ...context };  // payroll
        if (this.model.root) {  // payroll
            this.model.root.config.context = this.model.config.context;  // payroll
        }  // payroll
    }

    /** Save the current record and let the server auto-compute it. */
    async _saveAndCompute({ logInputs = false } = {}) {  // payroll
        if (this._autoComputing) {  // payroll
            return false;  // payroll
        }  // payroll
        this._autoComputing = true;  // payroll
        try {  // payroll
            const context = this._contextWithFlags({ logInputs });  // payroll
            this._setModelContext(context);  // payroll
            const saved = await this.model.root.save({  // payroll
                reload: true,  // payroll
                onError: (error, options) => this.onSaveError(error, options, false),  // payroll
            });  // payroll
            if (saved) {  // payroll
                this._lastKey = this._fieldValueKey(this.rootData);  // payroll
                this._savedKey = this._lastKey;  // payroll
                this.env.config.setDisplayName(this.displayName());  // payroll
            }  // payroll
            return saved;  // payroll
        } finally {  // payroll
            this._autoComputing = false;  // payroll
        }  // payroll
    }

    /** Ask before recomputing only when manual line edits would be discarded. */
    _withManualEditConfirmation({ onConfirm, onCancel } = {}) {  // payroll
        if (!this.hasManualLineEdits) {  // payroll
            return onConfirm?.();  // payroll
        }  // payroll
        if (this._confirmOpen) {  // payroll
            return;  // payroll
        }  // payroll
        this._confirmOpen = true;  // payroll
        this.dialogService.add(ConfirmationDialog, {  // payroll
            title: this.env._t("Recompute Payslip"),  // payroll
            body: this.env._t(  // payroll
                "Manual line edits will be discarded when this payslip is recomputed. Continue?"  // payroll
            ),  // payroll
            confirmLabel: this.env._t("Recompute"),  // payroll
            cancelLabel: this.env._t("Discard"),  // payroll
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

    /** R20: recompute a draft non-credit-note payslip on the watched changes. */
    async _handleAutoCompute(changes = {}) {  // payroll
        if (!this.model.root || !this.isDraftPayslip || this.rootData.credit_note) {  // payroll
            return;  // payroll
        }  // payroll
        const changed = Object.keys(changes || {});  // payroll
        if (!changed.length) {  // payroll
            return;  // payroll
        }  // payroll
        const hasKeyChange = KEY_FIELDS.some((field) => changed.includes(field));  // payroll
        const hasInputChange = INPUT_FIELDS.some((field) => changed.includes(field));  // payroll
        const hasWorkedDaysChange = WORKED_DAYS_FIELDS.some((field) => changed.includes(field));  // payroll
        // The nested input/worked-day/line changes come through as dirty x2many records
        // without always being listed in the root changes object.
        const inputDirty = this._x2manyDirty("input_line_ids");  // payroll
        const workedDirty = this._x2manyDirty("worked_days_line_ids");  // payroll
        if (!hasKeyChange && !hasInputChange && !hasWorkedDaysChange && !inputDirty && !workedDirty) {  // payroll
            return;  // payroll
        }  // payroll
        if (!this.hasEmployee) {  // payroll
            return;  // payroll
        }  // payroll
        const currentKey = this._fieldValueKey(this.rootData);  // payroll
        const periodChanged = PERIOD_FIELDS.some((field) => changed.includes(field));  // payroll
        // R20: worked-days changes recompute silently; employee/version/period/input go
        // through the manual-edit confirmation (no dialog when the lines are unmodified).
        if (hasWorkedDaysChange || workedDirty) {  // payroll
            if (!this._confirmOpen) {  // payroll
                await this._saveAndCompute({ logInputs: false });  // payroll
            }  // payroll
            return;  // payroll
        }  // payroll
        const needsConfirmation = this.hasManualLineEdits && (  // payroll
            hasKeyChange || periodChanged || hasInputChange || inputDirty  // payroll
        );  // payroll
        if (!needsConfirmation) {  // payroll
            await this._saveAndCompute({ logInputs: hasInputChange || inputDirty });  // payroll
            return;  // payroll
        }  // payroll
        const previousData = this._savedSnapshot || null;  // payroll
        const previousKey = this._savedKey || this._lastKey || currentKey;  // payroll
        await this._withManualEditConfirmation({  // payroll
            onConfirm: async () => {  // payroll
                await this._saveAndCompute({ logInputs: hasInputChange || inputDirty });  // payroll
            },  // payroll
            onCancel: async () => {  // payroll
                await this._restoreSnapshot(previousData, previousKey);  // payroll
            },  // payroll
        });  // payroll
    }

    _x2manyDirty(fieldName) {  // payroll
        const list = this.rootData[fieldName];  // payroll
        if (!list || !list.records) {  // payroll
            return false;  // payroll
        }  // payroll
        return Boolean(  // payroll
            list.records.some((rec) => rec.isDirty?.() || rec._changes) ||  // payroll
            (list._commands && list._commands.length)  // payroll
        );  // payroll
    }

    _snapshot() {  // payroll
        return {  // payroll
            key: this._fieldValueKey(this.rootData),  // payroll
            values: {  // payroll
                employee_id: this.rootData.employee_id,  // payroll
                version_id: this.rootData.version_id,  // payroll
                struct_id: this.rootData.struct_id,  // payroll
                date_from: this.rootData.date_from,  // payroll
                date_to: this.rootData.date_to,  // payroll
            },  // payroll
        };  // payroll
    }

    async _restoreSnapshot(snapshot, previousKey) {  // payroll
        // R20: refusing the dialog restores the previous field values.
        const target = snapshot?.values || {};  // payroll
        const patch = {};  // payroll
        for (const field of KEY_FIELDS) {  // payroll
            if (field in target) {  // payroll
                patch[field] = target[field];  // payroll
            }  // payroll
        }  // payroll
        this.model.root.update(patch);  // payroll
        this._lastKey = previousKey || this._fieldValueKey(this.rootData);  // payroll
        return true;  // payroll
    }

    _captureDirtySnapshot() {  // payroll
        if (!this.rootData || this._autoComputing) {  // payroll
            return;  // payroll
        }  // payroll
        if (!this._snapshotTaken) {  // payroll
            this._snapshotTaken = true;  // payroll
        }  // payroll
    }

    async onRecordChanged(record, changes = {}) {  // payroll
        await super.onRecordChanged(record, changes);  // payroll
        if (!record?.isRoot) {  // payroll
            return;  // payroll
        }  // payroll
        if (this._autoComputing || this._confirmOpen) {  // payroll
            return;  // payroll
        }  // payroll
        if (!this.isDraftPayslip || this.rootData.credit_note) {  // payroll
            return;  // payroll
        }  // payroll
        const changed = Object.keys(changes || {});  // payroll
        if (!changed.length) {  // payroll
            return;  // payroll
        }  // payroll
        await this._handleAutoCompute(changes);  // payroll
    }

    async onRecordSaved(record, changes) {  // payroll
        await super.onRecordSaved(record, changes);  // payroll
        if (record?.isRoot) {  // payroll
            this._lastKey = this._fieldValueKey(this.rootData);  // payroll
            this._savedKey = this._lastKey;  // payroll
            this._savedSnapshot = null;  // payroll
        }  // payroll
    }

    async onRootLoaded() {  // payroll
        await super.onRootLoaded();  // payroll
        const root = this.model.root;  // payroll
        if (!root) {  // payroll
            return;  // payroll
        }  // payroll
        this._lastKey = this._fieldValueKey(this.rootData);  // payroll
        // R20/W2: a brand-new draft payslip with an employee is saved and computed
        // immediately; without an employee it is computed once one is chosen.
        if (root.isNew && this.canComputePayslip) {  // payroll
            await this._saveAndCompute({ logInputs: false });  // payroll
        }  // payroll
    }

    getStaticActionMenuItems() {  // payroll
        const items = super.getStaticActionMenuItems();  // payroll
        const payrollItems = {  // payroll
            computePayslip: {  // payroll
                isAvailable: () => this.canComputePayslip,  // payroll
                sequence: 5,  // payroll
                icon: "refresh",  // payroll
                description: this.env._t("Compute"),  // payroll
                callback: () => this.computePayslip(),  // payroll
            },  // payroll
        };  // payroll
        for (const item of Object.values(items)) {  // payroll
            if ((item.sequence || 0) <= 10) {  // payroll
                item.sequence = (item.sequence || 0) + 20;  // payroll
            }  // payroll
        }  // payroll
        return { ...items, ...payrollItems };  // payroll
    }

    async computePayslip() {  // payroll
        if (!this.canComputePayslip) {  // payroll
            return;  // payroll
        }  // payroll
        await this._withManualEditConfirmation({  // payroll
            onConfirm: async () => {  // payroll
                await this._saveAndCompute({ logInputs: false });  // payroll
            },  // payroll
        });  // payroll
    }
}

export const hrPayrollPayslipFormView = {  // payroll
    ...formView,  // payroll
    Controller: HrPayrollPayslipFormController,  // payroll
};

registry.category("views").add("hr_payroll_payslip_form", hrPayrollPayslipFormView);  // payroll
