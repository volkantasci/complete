// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { x2ManyField } from "@web/views/fields/x2many/x2many_field";
import {
    SkillsListRenderer,
    SkillsX2ManyField,
} from "@hr_skills/fields/skills_one2many/skills_one2many";

function buildAppraisalSkillDefaults(record, baseContext) {
    const empValue = record.data.employee_id;
    const empId = empValue ? empValue.id || empValue[0] || false : false;
    return {
        ...(baseContext || {}),
        default_appraisal_id: record.resId || false,
        default_employee_id: empId,
    };
}

export class AppraisalSkillsListRenderer extends SkillsListRenderer {
    static template = "hr_appraisal_skills.AppraisalSkillsListRenderer";

    onClickSortColumn() {
        // Grouped skill rows preserve canonical skill-type ordering.
    }

    groupedList(list) {
        const grouped = {};
        for (const record of list.records) {
            const data = record.data;
            const group = data[this.groupBy];
            const groupId = group ? Number.parseInt(group.id || group[0] || 0, 10) : 0;
            const label =
                (group && (group.display_name || group[1])) ||
                data.skill_type_name ||
                _t("Other");
            const key = groupId ? `type_${groupId}` : `label_${label}`;
            if (!grouped[key]) {
                grouped[key] = {
                    id: groupId,
                    name: label,
                    list: { records: [] },
                };
            }
            grouped[key].list.records.push(record);
        }
        return grouped;
    }

    get isEditable() {
        if (this.props.editable === false) {
            return false;
        }
        const actions = this.props.activeActions;
        return actions ? Boolean(actions.create || actions.delete) : true;
    }

    get canConfigureSkillLibrary() {
        return Boolean(this.isEditable && this.IsHrUser);
    }

    get hasSkillRows() {
        return this.props.list.records.length > 0;
    }

    async onAddNewSkillClick() {
        await this.props.onAdd({ context: {} });
    }
}

export class AppraisalSkillsX2ManyField extends SkillsX2ManyField {
    static components = {
        ...SkillsX2ManyField.components,
        ListRenderer: AppraisalSkillsListRenderer,
    };

    getWizardTitleName() {
        return _t("Assess Skill");
    }

    async onAdd({ context, editable } = {}) {
        const mergedContext = buildAppraisalSkillDefaults(this.props.record, context);
        return this.openNewSkillDialog(mergedContext, editable);
    }

    async openNewSkillDialog(context, editable) {
        return x2ManyField.component.prototype.onAdd.call(this, { context, editable });
    }
}

export const appraisalSkillsX2ManyField = {
    ...x2ManyField,
    component: AppraisalSkillsX2ManyField,
};

registry.category("fields").add("appraisal_skills_one2many", appraisalSkillsX2ManyField);
