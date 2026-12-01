// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

export class HelpdeskSmileyBadgeField extends Component {
    static template = "helpdesk.HelpdeskSmileyBadgeField";
    props = useProps({ ...standardFieldProps });

    get ratingValue() {
        return Number(this.props.record.data[this.props.name] || 0);
    }

    get sentimentInfo() {
        const val = this.ratingValue;
        if (val >= 3.5) {
            return {
                icon: "sentiment_satisfied",
                colorClass: "text-success",
                title: _t("Satisfied (%s / 5)", val.toFixed(1)),
            };
        }
        if (val >= 2.0) {
            return {
                icon: "sentiment_neutral",
                colorClass: "text-warning",
                title: _t("Neutral (%s / 5)", val.toFixed(1)),
            };
        }
        if (val > 0) {
            return {
                icon: "sentiment_dissatisfied",
                colorClass: "text-danger",
                title: _t("Dissatisfied (%s / 5)", val.toFixed(1)),
            };
        }
        return null;
    }
}

export const helpdeskSmileyBadgeField = {
    component: HelpdeskSmileyBadgeField,
    displayName: _t("Helpdesk Rating Smiley"),
    supportedTypes: ["float", "integer"],
};

registry.category("fields").add("helpdesk_smiley_badge", helpdeskSmileyBadgeField);
