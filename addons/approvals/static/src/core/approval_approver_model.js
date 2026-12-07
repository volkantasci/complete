// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Activity } from "@mail/core/common/activity_model";
import { fields, Record } from "@mail/model/export";
import { patch } from "@web/core/utils/patch";

const APPROVER_MODEL = "approval.approver";

export class CompleteApprovalApproverRecord extends Record {
    static _name = APPROVER_MODEL;

    /** @type {number} */
    id;
    /** @type {string|undefined} */
    status;
    user_id = fields.One("res.users");
}

CompleteApprovalApproverRecord.register();

patch(Activity.prototype, {
    setup() {
        super.setup();
        this.approver_id = fields.One(APPROVER_MODEL);
    },
});
