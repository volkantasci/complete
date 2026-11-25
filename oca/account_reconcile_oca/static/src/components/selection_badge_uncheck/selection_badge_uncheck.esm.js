import {
    BadgesMany2oneField,
    badgesMany2oneField,
} from "@web/views/fields/badges_many2one/badges_many2one_field";
import {registry} from "@web/core/registry";

// Odoo 20: the many2one badges field can deselect the active badge by itself
// (canDeselect), so this widget only forces that option on.
export class FieldSelectionBadgeUncheck extends BadgesMany2oneField {}

export const FieldSelectionBadgeUncheckField = {
    ...badgesMany2oneField,
    component: FieldSelectionBadgeUncheck,
    supportedTypes: ["many2one"],
    extractProps: (fieldInfo, dynamicInfo) => ({
        ...badgesMany2oneField.extractProps(fieldInfo, dynamicInfo),
        canDeselect: true,
    }),
};
registry
    .category("fields")
    .add("selection_badge_uncheck", FieldSelectionBadgeUncheckField);
