// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const ConflictFieldBase = Component;

export class ConflictingEmissionIdsField extends ConflictFieldBase {
    static template = ("esg_hr_fleet." + "ConflictingEmissionIdsField");
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
    }

    get conflictIds() {
        const value = this.props.record.data[this.props.name];
        if (!value) {
            return [];
        }
        if (Array.isArray(value)) {
            return value.map((item) =>
                typeof item === "object" && item !== null ? item.id : item
            );
        }
        if (Array.isArray(value.records)) {
            return value.records.map((record) => record.resId);
        }
        return [];
    }

    get hasConflicts() {
        return this.conflictIds.length > 0;
    }

    async openConflicts() {
        const record = this.props.record;
        if (!record.resId) {
            return;
        }
        const action = await this.orm.call(
            record.resModel,
            "action_show_conflicting_emissions",
            [[record.resId]]
        );
        if (action) {
            this.action.doAction(action);
        }
    }
}

const ConflictFieldWidget = ConflictingEmissionIdsField;

registry.category("fields").add("conflicting_emission_ids", {
    component: ConflictFieldWidget,
    supportedTypes: ["many2many"],
    displayName: _t("Conflicting Emissions"),
});
