// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { fields, Record } from "@mail/model/export";
import { ResourceResource } from "@resource_mail/core/common/resource_resource_model";
import { patch } from "@web/core/utils/patch";

export class CompletePlanningRoleRecord extends Record {
    static _name = "planning.role";

    /** @type {number} */
    id;
    /** @type {string|undefined} */
    name;
    /** @type {number} */
    color = 0;
}

CompletePlanningRoleRecord.register();

const ROLE_MODEL = "planning.role";
patch(ResourceResource.prototype, {
    setup() {
        super.setup();
        this.color = 0;
        this.role_ids = fields.Many(ROLE_MODEL);
        this.default_role_id = fields.One(ROLE_MODEL);
    },
});
