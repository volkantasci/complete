// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { useService } from "@web/core/utils/hooks";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

export class QcWsValidationController extends FormController {
    setup() {
        super.setup();
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    get _wizardQueue() {
        const ids = this.props.context?.default_check_ids;
        return Array.isArray(ids) ? ids : [];
    }

    get _stepIndex() {
        return Number(this.props.context?.position_current_check || 1);
    }

    get hasWizard() {
        return Boolean(this.props.context?.quality_wizard_id);
    }

    get canStepPrevious() {
        return this.hasWizard && this._stepIndex > 1;
    }

    get canStepNext() {
        return this.hasWizard && this._stepIndex < this._wizardQueue.length;
    }

    async _runModalMethod(methodName, saveFirst) {
        if (saveFirst) {
            const ok = await this.model.root.save();
            if (!ok) {
                return;
            }
        }
        const resId = this.model.root.resId;
        const result = await this.orm.call("quality.check", methodName, [[resId]], {
            context: this.props.context || {},
        });
        if (result && typeof result === "object") {
            const opts =
                result.type === "ir.actions.act_window" && result.target === "new"
                    ? { stackPosition: "replaceCurrentAction" }
                    : {};
            await this.actionService.doAction(result, opts);
        } else {
            await this.actionService.doAction({ type: "ir.actions.act_window_close" });
        }
    }

    onValidateWorksheet() {
        return this._runModalMethod("action_worksheet_check", true);
    }

    onPreviousWorksheet() {
        return this._runModalMethod("action_generate_previous_window", true);
    }

    onNextWorksheet() {
        return this._runModalMethod("action_generate_next_window", true);
    }

    onDiscardWorksheet() {
        return this._runModalMethod("action_worksheet_discard", false);
    }
}

export const qcWsValidationView = {
    ...formView,
    Controller: QcWsValidationController,
    buttonDialogTemplate: "quality_control_worksheet.ValidationButtons",
};

registry.category("views").add("worksheet_validation", qcWsValidationView);
