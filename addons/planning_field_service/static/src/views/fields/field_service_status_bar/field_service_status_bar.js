// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, useProps } from "@odoo/owl";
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
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
    }

    get state() {
        return this.props.record.data.state || "1_draft";
    }

    get canSignIn() {
        return this.state === "2_published";
    }

    get canComplete() {
        return this.state === "3_in_progress";
    }

    get steps() {
        const currentIndex = STEPS.findIndex((s) => s.key === this.state);
        return STEPS.map((step, index) => ({
            ...step,
            active: step.key === this.state,
            done: index < currentIndex,
        }));
    }

    async onSignIn() {
        await this._call("action_sign_in");
    }

    async onComplete() {
        await this._call("action_complete", [true]);
    }

    async onStepClick(step) {
        if (step.key === "2_published" && this.canSignIn) {
            await this.onSignIn();
        } else if (step.key === "4_completed" && this.canComplete) {
            await this.onComplete();
        }
    }

    async _call(method, args = []) {
        const record = this.props.record;
        await this.orm.call(record.resModel, method, [[record.resId], ...args], {
            context: record.context,
        });
        await record.model.load();
    }
}

export const fieldServiceSlotStatusBarField = {
    component: FieldServiceSlotStatusBarField,  // status bar widget
    supportedTypes: ["selection"],
};

registry.category("fields").add("field_service_slot_status_bar", fieldServiceSlotStatusBarField);
