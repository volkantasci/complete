// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatDate } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { x2ManyField as coreX2ManyField } from "@web/views/fields/x2many/x2many_field";

function displayDate(value) {
    if (!value) {
        return "";
    }
    try {
        return formatDate(value);
    } catch {
        return String(value);
    }
}

export class EsgDateTimeField extends Component {
    static template = "esg.EsgDateTimeField";
    props = useProps({
        ...standardFieldProps,
        options: t.object().optional({}),
    });

    get startDate() {
        return displayDate(this.props.record.data[this.props.name]);
    }

    get endDate() {
        const endField = this.props.options?.end_field || "date_end";
        return displayDate(this.props.record.data[endField]);
    }

    get hasRange() {
        return Boolean(this.endDate);
    }
}

export class EsgListDateTimeField extends EsgDateTimeField {
    static template = "esg.EsgListDateTimeField";
}

// Baseline aliases kept so existing imports keep resolving.
export const EsgDateRangeField = EsgDateTimeField;
export const EsgListDateRangeField = EsgListDateTimeField;

export class ReportTypeSelectionField extends Component {
    static template = "esg.ReportTypeSelection";
    props = useProps({ ...standardFieldProps });

    get label() {
        const value = this.props.record.data[this.props.name];
        const def = this.props.record.fields?.[this.props.name];
        const selection = Array.isArray(def?.selection) ? def.selection : [];
        const found = selection.find(([key]) => key === value);
        return found ? found[1] : value || "";
    }
}

export class StakeholderScoreSelectionField extends Component {
    static template = "esg.StakeholderScoreSelection";
    props = useProps({ ...standardFieldProps });

    get value() {
        return Number(this.props.record.data[this.props.name] || 0);
    }

    get choices() {
        return [1, 2, 3, 4, 5];
    }

    isActive(choice) {
        return this.value > 0 && choice <= Math.round(this.value);
    }

    async selectScore(choice) {
        if (this.props.readonly) {
            return;
        }
        await this.props.record.update({ [this.props.name]: choice });
    }
}

export class EsgValueField extends Component {
    static template = "esg.EsgValue";
    props = useProps({ ...standardFieldProps });

    get value() {
        const raw = this.props.record.data[this.props.name];
        if (raw === false || raw === undefined || raw === null) {
            return "0.00";
        }
        return Number(raw).toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
        });
    }
}

registry.category("fields").add("esg_daterange", {
    component: EsgDateTimeField,
    supportedTypes: ["date"],
    extractProps: ({ options }) => ({ options: options || {} }),
});

registry.category("fields").add("esg_list_daterange", {
    component: EsgListDateTimeField,
    supportedTypes: ["date"],
    extractProps: ({ options }) => ({ options: options || {} }),
});

registry.category("fields").add("report_type_" + "selection", {
    component: (ReportTypeSelectionField),
    supportedTypes: ["selection"],
    displayName: _t("Report Type"),
});

registry.category("fields").add("stakeholder_score_" + "selection", {
    component: (StakeholderScoreSelectionField),
    supportedTypes: ["integer", "float"],
    displayName: _t("Severity Score"),
});

registry.category("fields").add("emission_factor_" + "x2many", {
    ...coreX2ManyField,
    displayName: _t("Emission Factor Lines"),
});

registry.category("fields").add("esg_value", {
    component: EsgValueField,
    supportedTypes: ["float", "monetary"],
    displayName: _t("ESG Value"),
});
