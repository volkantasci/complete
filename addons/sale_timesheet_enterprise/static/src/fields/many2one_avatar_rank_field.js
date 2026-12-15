// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { t, useProps } from "@odoo/owl";
import { Many2OneAvatarUserField, many2OneAvatarUserField, many2OneAvatarUserFieldProps } from "@mail/views/web/fields/many2one_avatar_user_field/many2one_avatar_user_field";

export class Many2OneAvatarRankField extends Many2OneAvatarUserField {
    props = useProps({
        ...many2OneAvatarUserFieldProps,
        withCommand: t.boolean().optional(),
    });
}

export const many2OneAvatarRankField = {
    ...many2OneAvatarUserField,
    component: Many2OneAvatarRankField,
};

registry.category("fields").add("many2one_avatar_rank", many2OneAvatarRankField);
