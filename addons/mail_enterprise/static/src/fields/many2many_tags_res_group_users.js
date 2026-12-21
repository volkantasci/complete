// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Domain } from "@web/core/domain";
import { registry } from "@web/core/registry";
import {
    Many2ManyTagsAvatarUserField,
    many2ManyTagsAvatarUserField,
} from "@mail/views/web/fields/many2many_avatar_user_field/many2many_avatar_user_field";

export class Many2ManyTagsResGroupUsers extends Many2ManyTagsAvatarUserField {
    get responsibleIds() {
        const field = this.props.record.data.responsible_ids;
        if (!field) {
            return [];
        }
        if (field.currentIds) {
            return field.currentIds;
        }
        return (field.records || []).map((record) => record.resId);
    }

    getDomain() {
        const domain = super.getDomain();
        if (!this.responsibleIds.length) {
            return domain;
        }
        return Domain.and([
            domain,
            [["id", "not in", this.responsibleIds]],
        ]).toList(this.props.context);
    }

    get tags() {
        const responsibleIds = new Set(this.responsibleIds);
        return this.props.record.data[this.props.name].records
            .filter((record) => !responsibleIds.has(record.resId))
            .map((record) => ({ id: record.id, props: this.getTagProps(record) }));
    }
}

export const many2ManyTagsResGroupUsers = {
    ...many2ManyTagsAvatarUserField,
    component: Many2ManyTagsResGroupUsers,
    additionalClasses: ["o_field_many2many_tags_avatar"],
};

registry.category("fields").add("many2many_tags_res_group_users", many2ManyTagsResGroupUsers);
