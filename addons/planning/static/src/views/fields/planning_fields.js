// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import * as avatarResource from "@resource_mail/views/fields/many2many_avatar_resource/many2many_avatar_resource_field";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { DateTimeField, dateRangeField } from "@web/views/fields/datetime/datetime_field";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { statusBarField } from "@web/views/fields/statusbar/statusbar_field";

export function formatPlanningHours(hours) {
    const mins = Math.round(Math.max(0, Number(hours) || 0) * 60);
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return m === 0 ? `${h}h` : `${h}h ${String(m).padStart(2, "0")}m`;
}

// 1. Planning Resource Avatar Field (Open Shift placeholder + role card trigger)
function buildPlanningResourceComponent(BaseComponent) {
    return class PlanningAvatarResource extends BaseComponent {
        get placeholder() {
            return this.props.placeholder || _t("Open Shift");
        }

        get specification() {
            return {
                ...super.specification,
                role_ids: { fields: { display_name: {}, color: {} } },
            };
        }

        displayAvatarCard(record) {
            if (this.uiService.isSmall || this.relation !== "resource.resource") {
                return false;
            }
            if (record.data.resource_type === "user") {
                return true;
            }
            return (record.data.role_ids?.count || 0) > 1;
        }
    };
}

const fieldReg = registry.category("fields");
for (const [key, baseDesc, BaseComp] of [
    [
        "planning_many2many_avatar_resource",
        avatarResource.many2ManyAvatarResourceField,
        avatarResource.Many2ManyAvatarResourceField,
    ],
    [
        "list.planning_many2many_avatar_resource",
        avatarResource.listMany2ManyAvatarResourceField,
        avatarResource.ListMany2ManyAvatarResourceField,
    ],
    [
        "card.planning_many2many_avatar_resource",
        avatarResource.cardMany2ManyAvatarResourceField,
        avatarResource.CardMany2ManyAvatarResourceField,
    ],
]) {
    fieldReg.add(key, {
        ...baseDesc,
        component: buildPlanningResourceComponent(BaseComp),
    });
}

// 2. Material Name with Colored Wrench Badge
export class MaterialNameField extends Component {
    static template = "planning.MaterialNameField";
    props = useProps({ ...standardFieldProps });

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    get colorIndex() {
        return this.props.record.data.color || 0;
    }

    get isMaterial() {
        return this.props.record.data.resource_type === "material";
    }

    onInputChange(ev) {
        this.props.record.update({ [this.props.name]: ev.target.value });
    }
}

fieldReg.add("planning_material_name", {
    component: MaterialNameField,
    supportedTypes: ["char"],
    fieldDependencies: [
        { name: "color", type: "integer" },
        { name: "resource_type", type: "selection" },
    ],
});

// 3. Planned Date Range with Compact Hours Suffix
export class PlannedDateRangeWithAllocatedHoursField extends DateTimeField {
    static template = "planning.PlannedDateRangeWithAllocatedHoursField";

    get hoursSuffix() {
        const hrs = this.props.record.data.allocated_hours || 0;
        return hrs > 0 ? ` (${formatPlanningHours(hrs)})` : "";
    }

    get formattedRange() {
        const start = this.values[0];
        const end = this.values[1];
        if (!start) {
            return "";
        }
        const startText = this.getFormattedValue(0);
        if (!end) {
            return startText;
        }
        const sameDay = start.hasSame(end, "day");
        const endText = sameDay ? end.toFormat("t") : this.getFormattedValue(1);
        return `${startText} → ${endText}`;
    }
}

fieldReg.add("planned_date_range_with_allocated_hours", {
    ...dateRangeField,
    component: PlannedDateRangeWithAllocatedHoursField,
    fieldDependencies: (fieldInfo) => [
        ...dateRangeField.fieldDependencies(fieldInfo),
        { name: "allocated_hours", type: "float" },
    ],
});

// 4. Conflicting Shifts Banner Widget
export class CompleteConflictBannerField extends Component {
    static template = "planning.ConflictingSlotIdsField";
    props = useProps({ ...standardFieldProps });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ lines: [] });
        onWillStart(() => this._fetchConflicts(this.props));
        onWillUpdateProps((next) => this._fetchConflicts(next));
    }

    async _fetchConflicts(props) {
        const list = props.record.data[props.name];
        const ids = list?.currentIds || [];
        if (!ids.length) {
            this.state.lines = [];
            return;
        }
        const rows = await this.orm.read(
            "planning.slot",
            ids,
            ["start_datetime", "end_datetime", "role_id", "resource_ids"],
            { context: props.record.context }
        );
        this.state.lines = rows.map((row) => {
            const sd = row.start_datetime ? deserializeDateTime(row.start_datetime) : null;
            const ed = row.end_datetime ? deserializeDateTime(row.end_datetime) : null;
            const day = sd ? sd.toFormat("ccc, LLL d") : "";
            const span = sd && ed ? `${sd.toFormat("t")} - ${ed.toFormat("t")}` : "";
            const role = Array.isArray(row.role_id) ? row.role_id[1] : "";
            return {
                id: row.id,
                summary: [day, span, role].filter(Boolean).join(" "),
            };
        });
    }

    get conflictCount() {
        return this.state.lines.length;
    }

    get conflictSummary() {
        return this.state.lines.map((item) => item.summary).filter(Boolean).join(" • ");
    }

    async onOpenConflicts() {
        const resId = this.props.record.resId;
        if (!resId) {
            return;
        }
        const act = await this.orm.call("planning.slot", "action_see_overlaping_slots", [[resId]]);
        if (act) {
            await this.action.doAction(act);
        }
    }
}

fieldReg.add("conflicting_slot_ids", {
    component: CompleteConflictBannerField,
    supportedTypes: ["many2many"],
});

// 5. Slot Statusbar Selection Alias
fieldReg.add("slot_state_selection", { ...statusBarField });
