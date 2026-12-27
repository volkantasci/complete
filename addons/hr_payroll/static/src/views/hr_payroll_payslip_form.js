// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
// R20/W2, R42: payslip form controller. A draft, non-credit-note payslip with an
// employee auto-computes when the employee, contract version, structure or period
// changes, when an input changes and when a worked-days line changes. A
// confirmation dialog is shown only when the recompute would discard manually
// modified computation lines; refusing it restores the previous field values.
// The cog menu offers the Compute action.
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";  // payroll
import { registry } from "@web/core/registry";  // payroll
import { _t } from "@web/core/l10n/translation";  // payroll
import { FormController } from "@web/views/form/form_controller";  // payroll
import { formView } from "@web/views/form/form_view";  // payroll
import { useService } from "@web/core/utils/hooks";  // payroll

const KEY_FIELDS = ["employee_id", "version_id", "struct_id", "date_from", "date_to"];  // payroll
const INPUT_FIELDS = ["input_line_ids"];  // payroll
const WORKED_DAYS_FIELDS = ["worked_days_line_ids"];  // payroll

export class HrPayrollPayslipFormController extends FormController {  // payroll
    setup() {  // payroll
        super.setup();  // payroll
        this.orm = useService("orm");  // payroll
        this._confirmOpen = false;  // payroll
        this._autoComputing = false;  // payroll
        this._restoreInProgress = false;  // payroll
        this._pendingCompute = null;  // payroll
        this._pendingChanges = null;  // payroll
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
        return Boolean(  // payroll
            (this.rootData.line_ids?.records || []).some(  // payroll
                (line) => line.data?.manually_modified  // payroll
            ) || this._x2manyDirty(this.rootData.line_ids)  // payroll
        );  // payroll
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

    _contextWithFlags({ logInputs = false, skipCompute = false } = {}) {  // payroll
        return {  // payroll
            ...(this.model.config.context || {}),  // payroll
            payslip_form_auto_compute: true,  // payroll
            payslip_log_input_changes: Boolean(logInputs),  // payroll
            payslip_skip_auto_compute: Boolean(skipCompute),  // payroll
        };  // payroll
    }

    _setModelContext(context) {  // payroll
        this.model.config.context = { ...this.model.config.context, ...context };  // payroll
        if (this.model.root) {  // payroll
            this.model.root.config.context = this.model.config.context;  // payroll
        }  // payroll
    }

    /** Save the current record and run the server compute action. */
    async _saveAndCompute({ logInputs = false } = {}) {  // payroll
        if (this._autoComputing || !this.model.root) {  // payroll
            return false;  // payroll
        }  // payroll
        this._autoComputing = true;  // payroll
        try {  // payroll
            // R20/W2: the explicit compute action below performs the compute, so  // payroll
            // the save itself must not compute a second time.  // payroll
            this._setModelContext(  // payroll
                this._contextWithFlags({ logInputs, skipCompute: true })  // payroll
            );  // payroll
            const saved = await this.model.root.save({  // payroll
                reload: true,  // payroll
                onError: (error, options) => this.onSaveError(error, options, false),  // payroll
            });  // payroll
            if (saved && this.model.root.resId) {  // payroll
                await this.orm.call(  // payroll
                    "hr.payslip",  // payroll
                    "action_compute_payslip",  // payroll
                    [[this.model.root.resId]]  // payroll
                );  // payroll
                await this.model.root.load();  // payroll
            }  // payroll
            if (saved) {  // payroll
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
        let answered = false;  // payroll
        const answer = async (accepted) => {  // payroll
            if (answered) {  // payroll
                return;  // payroll
            }  // payroll
            answered = true;  // payroll
            this._confirmOpen = false;  // payroll
            if (accepted) {  // payroll
                await onConfirm?.();  // payroll
            } else {  // payroll
                await onCancel?.();  // payroll
            }  // payroll
        };  // payroll
        this.dialogService.add(ConfirmationDialog, {  // payroll
            title: _t("Recompute Payslip"),  // payroll
            body: _t(  // payroll
                "Manual line edits will be discarded when this payslip is recomputed. Continue?"  // payroll
            ),  // payroll
            confirmLabel: _t("Recompute"),  // payroll
            cancelLabel: _t("Discard"),  // payroll
            confirm: () => answer(true),  // payroll
            cancel: () => answer(false),  // payroll
            dismiss: () => answer(false),  // payroll
        });  // payroll
    }

    async _restorePreviousValues() {  // payroll
        // R20: refusing the confirmation restores the values last saved on the server.
        if (!this.model.root || this._restoreInProgress) {  // payroll
            return;  // payroll
        }  // payroll
        this._restoreInProgress = true;  // payroll
        try {  // payroll
            await this.model.root.load();  // payroll
            this.env.config.setDisplayName(this.displayName());  // payroll
        } finally {  // payroll
            this._restoreInProgress = false;  // payroll
        }  // payroll
        return true;  // payroll
    }

    _x2manyDirty(list) {  // payroll
        if (!list || !list.records) {  // payroll
            return false;  // payroll
        }  // payroll
        return Boolean(  // payroll
            (list._commands && list._commands.length) ||  // payroll
            list.records.some((rec) => rec.isNew || rec.dirty)  // payroll
        );  // payroll
    }

    _watchedChange(changes = {}) {  // payroll
        const changed = Object.keys(changes || {});  // payroll
        const hasKeyChange = changed.some((field) => KEY_FIELDS.includes(field));  // payroll
        const hasInputChange = INPUT_FIELDS.some((field) => changed.includes(field));  // payroll
        const hasWorkedDaysChange = WORKED_DAYS_FIELDS.some((field) => changed.includes(field));  // payroll
        const inputDirty = this._x2manyDirty(this.rootData.input_line_ids);  // payroll
        const workedDirty = this._x2manyDirty(this.rootData.worked_days_line_ids);  // payroll
        return {  // payroll
            hasKeyChange,  // payroll
            hasInputChange,  // payroll
            hasWorkedDaysChange,  // payroll
            inputDirty,  // payroll
            workedDirty,  // payroll
            watched: hasKeyChange || hasInputChange || hasWorkedDaysChange || inputDirty || workedDirty,  // payroll
        };  // payroll
    }

    /** R20: recompute a draft non-credit-note payslip on the watched changes. */
    async _handleAutoCompute(flags) {  // payroll
        if (this._restoreInProgress || !this.model.root) {  // payroll
            return;  // payroll
        }  // payroll
        if (!this.isDraftPayslip || this.rootData.credit_note || !this.hasEmployee) {  // payroll
            return;  // payroll
        }  // payroll
        // R20: a worked-days change recomputes silently; employee/version/structure/
        // period/input changes go through the manual-edit confirmation (no dialog
        // when the computation lines were not modified by hand).
        const inputRelated = flags.hasInputChange || flags.inputDirty;  // payroll
        if ((flags.hasWorkedDaysChange || flags.workedDirty) && !flags.hasKeyChange && !inputRelated) {  // payroll
            await this._saveAndCompute({ logInputs: false });  // payroll
            return;  // payroll
        }  // payroll
        await this._withManualEditConfirmation({  // payroll
            onConfirm: async () => {  // payroll
                await this._saveAndCompute({ logInputs: inputRelated });  // payroll
            },  // payroll
            onCancel: async () => {  // payroll
                await this._restorePreviousValues();  // payroll
            },  // payroll
        });  // payroll
    }

    _scheduleAutoCompute(flags) {  // payroll
        // The relational model calls onRecordChanged while holding its mutex, so the
        // save is scheduled on a later task: the mutex queues it after the current
        // update completes instead of deadlocking.
        if (this._pendingCompute) {  // payroll
            this._pendingChanges = {  // payroll
                hasKeyChange: this._pendingChanges.hasKeyChange || flags.hasKeyChange,  // payroll
                hasInputChange: this._pendingChanges.hasInputChange || flags.hasInputChange,  // payroll
                hasWorkedDaysChange:  // payroll
                    this._pendingChanges.hasWorkedDaysChange || flags.hasWorkedDaysChange,  // payroll
                inputDirty: flags.inputDirty,  // payroll
                workedDirty: flags.workedDirty,  // payroll
            };  // payroll
            return;  // payroll
        }  // payroll
        this._pendingChanges = { ...flags };  // payroll
        this._pendingCompute = new Promise((resolve) => setTimeout(resolve, 0))  // payroll
            .then(async () => {  // payroll
                const pending = this._pendingChanges || flags;  // payroll
                this._pendingChanges = null;  // payroll
                try {  // payroll
                    await this._handleAutoCompute(pending);  // payroll
                } finally {  // payroll
                    this._pendingCompute = null;  // payroll
                    if (this._pendingChanges) {  // payroll
                        this._scheduleAutoCompute(this._pendingChanges);  // payroll
                    }  // payroll
                }  // payroll
            });  // payroll
    }

    async onRecordChanged(record, changes = {}) {  // payroll
        await super.onRecordChanged(record, changes);  // payroll
        if (!record || record !== this.model.root) {  // payroll
            return;  // payroll
        }  // payroll
        if (this._autoComputing || this._confirmOpen || this._restoreInProgress) {  // payroll
            return;  // payroll
        }  // payroll
        if (!this.isDraftPayslip || this.rootData.credit_note) {  // payroll
            return;  // payroll
        }  // payroll
        const flags = this._watchedChange(changes);  // payroll
        if (!flags.watched) {  // payroll
            return;  // payroll
        }  // payroll
        this._scheduleAutoCompute(flags);  // payroll
    }

    async onRecordSaved(record, changes) {  // payroll
        await super.onRecordSaved(record, changes);  // payroll
        if (record && record === this.model.root) {  // payroll
            this._setModelContext(this._contextWithFlags({ logInputs: false }));  // payroll
        }  // payroll
    }

    async onRootLoaded() {  // payroll
        await super.onRootLoaded();  // payroll
        const root = this.model.root;  // payroll
        if (!root) {  // payroll
            return;  // payroll
        }  // payroll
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
                isAvailable: () => this.canComputePayslip && !this._confirmOpen,  // payroll
                sequence: 5,  // payroll
                icon: "refresh",  // payroll
                description: _t("Compute"),  // payroll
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
