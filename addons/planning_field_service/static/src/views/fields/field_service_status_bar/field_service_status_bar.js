// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const STEPS = [
    { key: "1_draft", label: _t("Draft") },
    { key: "2_published", label: _t("Scheduled") },
    { key: "3_in_progress", label: _t("In Progress") },
    { key: "4_completed", label: _t("Completed") },
];

export class FieldServiceSlotStatusBarField extends Component {
    static template = "planning_field_service.FieldServiceSlotStatusBarField";
    static components = { Dropdown, DropdownItem };
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
        this.ui = useService("ui");
        this.action = useService("action");
    }

    get state() {
        return this.props.record.data.state || "1_draft";
    }

    get isSmall() {
        return Boolean(this.ui.isSmall);
    }

    get currentStepLabel() {
        const found = STEPS.find((s) => s.key === this.state);
        return found ? found.label : _t("Draft");
    }

    get steps() {
        const currentIndex = STEPS.findIndex((s) => s.key === this.state);
        return STEPS.map((step, index) => ({
            ...step,
            active: step.key === this.state,
            done: index < currentIndex,
        }));
    }

    async onStepClick(step) {
        if (!step || step.key === this.state || !this.props.record.resId) {
            return;
        }
        if (step.key === "3_in_progress" && this.state === "2_published") {
            await this._call("action_sign_in");
        } else if (step.key === "4_completed" && this.state === "3_in_progress") {
            await this._call("action_complete", [true]);
        } else if (step.key === "2_published" && this.state === "1_draft") {
            await this._call("action_send");
        }
    }

    async _call(method, args = []) {
        const record = this.props.record;
        const result = await this.orm.call(record.resModel, method, [[record.resId], ...args], {
            context: record.context,
        });
        await record.model.load();
        if (result && result.type) {
            await this.action.doAction(result);
        }
    }
}

export const fieldServiceSlotStatusBarField = {
    component: FieldServiceSlotStatusBarField,
    supportedTypes: ["selection"],
};

registry.category("fields").add("field_service_slot_status_bar", fieldServiceSlotStatusBarField);
