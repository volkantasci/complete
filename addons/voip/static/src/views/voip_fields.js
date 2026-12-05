// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import {
    formatSimpleDatetime,
    formatVoipDuration,
    getCallStatusMeta,
} from "../core/voip_utils";

const formattersReg = registry.category("formatters");
const fieldsReg = registry.category("fields");

formattersReg.add("voip_duration", (rawVal) =>
    rawVal === false || rawVal === null || rawVal === undefined ? "" : formatVoipDuration(rawVal)
);

const MODEL_ICON_BY_NAME = {
    "res.partner": "person",
    "crm.lead": "assignment",
    "helpdesk.ticket": "support_agent",
};

export class VoipCallStatusBadgeField extends Component {
    static template = "voip.VoipCallStatusBadgeField";
    props = useProps(standardFieldProps);

    setup() {
        this.voipSvc = useService("voip");
    }

    get meta() {
        const { record, name } = this.props;
        const liveSessions = this.voipSvc?.state?.sessions || [];
        const isLiveLocal = liveSessions.some((sess) => sess.callId === record.resId);
        return getCallStatusMeta(record.data[name], record.data.direction || "outgoing", {
            isLiveLocal,
        });
    }
}

export class VoipDurationField extends Component {
    static template = "voip.VoipDurationField";
    props = useProps(standardFieldProps);

    get formatted() {
        const seconds = this.props.record.data[this.props.name];
        return seconds === false || seconds === null || seconds === undefined
            ? "0s"
            : formatVoipDuration(seconds);
    }
}

export class VoipFlagPhoneField extends Component {
    static template = "voip.VoipFlagPhoneField";
    props = useProps(standardFieldProps);

    get flagUrl() {
        return this.props.record.data.country_flag_url || "";
    }

    get displayPhone() {
        const row = this.props.record.data;
        return row.phone_number_formatted || row[this.props.name] || "";
    }
}

export class VoipSimpleDatetimeField extends Component {
    static template = "voip.VoipSimpleDatetimeField";
    props = useProps(standardFieldProps);

    get formatted() {
        return formatSimpleDatetime(this.props.record.data[this.props.name]);
    }
}

export class VoipCallIndicatorsField extends Component {
    static template = "voip.VoipCallIndicatorsField";
    props = useProps(standardFieldProps);

    get hasRecording() {
        return Boolean(this.props.record.data[this.props.name]);
    }
}

export class Many2OneReferenceIconField extends Component {
    static template = "voip.Many2OneReferenceIconField";
    props = useProps(standardFieldProps);

    setup() {
        this.actionSvc = useService("action");
    }

    get resModel() {
        const mf = this.props.record.fields[this.props.name]?.model_field;
        return mf ? this.props.record.data[mf] : "";
    }

    get targetInfo() {
        const val = this.props.record.data[this.props.name];
        if (!val) {
            return null;
        }
        if (typeof val === "object" && val.resId) {
            return { resId: val.resId, displayName: val.displayName || `#${val.resId}` };
        }
        return typeof val === "number" && val > 0 ? { resId: val, displayName: `#${val}` } : null;
    }

    get modelIcon() {
        return MODEL_ICON_BY_NAME[this.resModel] || "description";
    }

    async onOpenTarget(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        if (!this.targetInfo || !this.resModel) {
            return;
        }
        await this.actionSvc.doAction({
            type: "ir.actions.act_window",
            res_model: this.resModel,
            res_id: this.targetInfo.resId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }
}

export class CountryFlagUrlField extends Component {
    static template = "voip.CountryFlagUrlField";
    props = useProps(standardFieldProps);

    get flagUrl() {
        return this.props.record.data[this.props.name] || "";
    }
}

const VOIP_FIELD_WIDGETS = [
    [
        "voip_call_status_badge",
        {
            component: VoipCallStatusBadgeField,
            displayName: _t("Call Status Badge"),
            supportedTypes: ["selection"],
            fieldDependencies: [{ name: "direction", type: "selection" }],
        },
    ],
    [
        "voip_duration",
        {
            component: VoipDurationField,
            displayName: _t("Call Duration"),
            supportedTypes: ["integer", "float"],
        },
    ],
    [
        "voip_flag_phone",
        {
            component: VoipFlagPhoneField,
            displayName: _t("Flag & Phone Number"),
            supportedTypes: ["char"],
            fieldDependencies: [
                { name: "country_flag_url", type: "char" },
                { name: "phone_number_formatted", type: "char" },
            ],
        },
    ],
    [
        "voip_simple_datetime",
        {
            component: VoipSimpleDatetimeField,
            displayName: _t("Relative Call Datetime"),
            supportedTypes: ["datetime"],
        },
    ],
    [
        "voip_call_indicators",
        {
            component: VoipCallIndicatorsField,
            displayName: _t("Call Recording Indicator"),
            supportedTypes: ["boolean"],
        },
    ],
    [
        "many2one_reference_icon",
        {
            component: Many2OneReferenceIconField,
            displayName: _t("Logged Record Reference"),
            supportedTypes: ["many2one_reference"],
            relatedFields: [{ name: "display_name", type: "char" }],
        },
    ],
    [
        "country_flag_url",
        {
            component: CountryFlagUrlField,
            displayName: _t("Country Flag"),
            supportedTypes: ["char"],
        },
    ],
];

for (const [widgetKey, widgetSpec] of VOIP_FIELD_WIDGETS) {
    fieldsReg.add(widgetKey, widgetSpec);
}
