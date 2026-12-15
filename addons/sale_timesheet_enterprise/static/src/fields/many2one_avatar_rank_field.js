// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registry } from "@web/core/registry";
import { Many2OneAvatarUserField, many2OneAvatarUserField } from "@mail/views/web/fields/many2one_avatar_user_field/many2one_avatar_user_field";

export class Many2OneAvatarRankField extends Many2OneAvatarUserField {}

export const many2OneAvatarRankField = {
    ...many2OneAvatarUserField,
    component: Many2OneAvatarRankField,
};

registry.category("fields").add("many2one_avatar_rank", many2OneAvatarRankField);
