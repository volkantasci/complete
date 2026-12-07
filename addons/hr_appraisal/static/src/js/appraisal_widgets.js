// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { Component, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { BooleanToggleField, booleanToggleField } from "@web/views/fields/boolean_toggle/boolean_toggle_field";
import { formatDate } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const { DateTime } = luxon;

export class AppraisalRelativeDateField extends Component {
    static template = "hr_appraisal.AppraisalRelativeDate";
    props = useProps({ ...standardFieldProps });

    get formattedDate() {
        const val = this.props.record.data[this.props.name];
        return val ? formatDate(val) : "";
    }

    get dateClass() {
        const val = this.props.record.data[this.props.name];
        const stage = this.props.record.data.state;
        if (!val || stage === "3_done") {
            return "text-muted";
        }
        const diff = val.startOf("day").diff(DateTime.local().startOf("day"), "days").days;
        if (diff < 0) {
            return "text-danger fw-semibold";
        }
        if (diff === 0) {
            return "text-warning fw-semibold";
        }
        return "";
    }
}

registry.category("fields").add("appraisal_relative_date", {
    component: AppraisalRelativeDateField,
    displayName: _t("Appraisal Date"),
    supportedTypes: ["date"],
    fieldDependencies: [{ name: "state", type: "selection" }],
});

export class BooleanToggleConfirmField extends BooleanToggleField {
    props = useProps({
        ...standardFieldProps,
        confirmMessage: t.string().optional(""),
        confirmField: t.string().optional(""),
    });

    setup() {
        super.setup();
        this.dialogService = useService("dialog");
    }

    async onChange(newValue) {
        const confirmField = this.props.confirmField;
        const isAuthor = confirmField ? Boolean(this.props.record.data[confirmField]) : true;
        if (newValue && !isAuthor && this.props.confirmMessage) {
            this.dialogService.add(ConfirmationDialog, {
                title: _t("Publish Employee Feedback"),
                body: this.props.confirmMessage,
                confirmLabel: _t("Publish"),
                cancelLabel: _t("Cancel"),
                confirm: async () => {
                    await super.onChange(true);
                },
                cancel: () => {
                    this.state.value = false;
                },
            });
            return;
        }
        await super.onChange(newValue);
    }
}

registry.category("fields").add("boolean_toggle_confirm", {
    ...booleanToggleField,
    component: BooleanToggleConfirmField,
    displayName: _t("Toggle with Confirmation"),
    extractProps({ options }, dynamicInfo) {
        return {
            readonly: dynamicInfo.readonly,
            confirmMessage: options.confirm_message || "",
            confirmField: options.confirm_field || "",
        };
    },
});

export class AppraisalPercentPieField extends Component {
    static template = "hr_appraisal.AppraisalPercentPie";
    props = useProps({ ...standardFieldProps });

    get ratioValue() {
        const raw = Number(this.props.record.data[this.props.name] || 0);
        return Math.max(0, Math.min(100, raw));
    }

    get pieBackground() {
        const pct = this.ratioValue;
        return `background: conic-gradient(#017e84 0% ${pct}%, #d5e6e8 ${pct}% 100%);`;
    }

    get parentTitle() {
        const parent = this.props.record.data.parent_id;
        if (!parent) {
            return _t("Goal Group");
        }
        return parent.display_name || (Array.isArray(parent) ? parent[1] : "") || _t("Parent Goal");
    }

    get ratioText() {
        const done = this.props.record.data.number_of_completed_sibling_goals || 0;
        const total = this.props.record.data.number_of_sibling_goals || 0;
        return `${done} / ${total}`;
    }
}

registry.category("fields").add("appraisal_percentpie", {
    component: AppraisalPercentPieField,
    displayName: _t("Goal Sibling Pie"),
    supportedTypes: ["float", "integer"],
    fieldDependencies: [
        { name: "parent_id", type: "many2one" },
        { name: "number_of_sibling_goals", type: "integer" },
        { name: "number_of_completed_sibling_goals", type: "integer" },
    ],
});

export class AppraisalManagerChatField extends Component {
    static template = "hr_appraisal.AppraisalManagerChat";
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
        this.mailStore = this.env.services["mail.store"] || null;
    }

    get managerRecords() {
        const list = this.props.record.data[this.props.name];
        return list && list.records ? list.records : [];
    }

    async openManagerChat(employeeId) {
        if (!employeeId || !this.mailStore) {
            return;
        }
        const rows = await this.orm.read("hr.employee.public", [employeeId], ["user_id"]);
        const userRef = rows?.[0]?.user_id;
        const userId = Array.isArray(userRef) ? userRef[0] : userRef;
        if (userId && typeof this.mailStore.openChat === "function") {
            await this.mailStore.openChat({ userId });
        }
    }
}

registry.category("fields").add("appraisal_manager_chat", {
    component: AppraisalManagerChatField,
    displayName: _t("Appraiser Chat Avatars"),
    supportedTypes: ["many2many"],
    relatedFields: [{ name: "display_name", type: "char" }],
});
