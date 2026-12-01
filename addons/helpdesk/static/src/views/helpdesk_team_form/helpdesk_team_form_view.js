// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

export class HelpdeskTeamFormController extends FormController {
    setup() {
        super.setup();
        this._hadSlaGroup = false;
        onWillStart(async () => {
            this._hadSlaGroup = await user.hasGroup("helpdesk.group_use_sla");
        });
    }

    async onRecordSaved(record, changes) {
        const res = await super.onRecordSaved(record, changes);
        if ("use_sla" in (changes || {})) {
            const features = await this.orm.call("helpdesk.team", "check_features_enabled", []);
            const nowHasSla = Boolean(features && features.use_sla);
            if (nowHasSla !== this._hadSlaGroup) {
                this._hadSlaGroup = nowHasSla;
                await this.actionService.doAction("reload_context");
            }
        }
        return res;
    }
}

export const helpdeskTeamFormView = {
    ...formView,
    Controller: HelpdeskTeamFormController,
};

registry.category("views").add("helpdesk_team_form", helpdeskTeamFormView);
