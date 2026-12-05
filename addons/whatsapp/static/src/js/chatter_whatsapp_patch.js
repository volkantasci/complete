/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { Thread } from "@mail/core/common/thread_model";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(Thread.prototype, {
    setup() {
        super.setup(...arguments);
        this.canSendWhatsapp = false;
    },
});

patch(Chatter.prototype, {
    onClickSendWhatsApp() {
        const thread = this.state.thread;
        if (!thread || !thread.model || !thread.id) {
            return;
        }
        this.env.services.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Send WhatsApp Message"),
                res_model: "whatsapp.composer",
                view_mode: "form",
                views: [[false, "form"]],
                target: "new",
                context: {
                    active_model: thread.model,
                    active_id: thread.id,
                    active_ids: [thread.id],
                },
            },
            {
                onClose: () => {
                    this.load(thread, ["messages"]);
                },
            }
        );
    },
});
