// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Activity } from "@mail/core/web/activity";
import { FileViewer } from "@web/core/file_viewer/file_viewer";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";

patch(FileViewer.prototype, {
    setup() {
        super.setup(...arguments);
        this.signOrm = useService("orm");
        this.signAction = useService("action");
        this.signNotification = useService("notification");
    },

    get canSignPdfFile() {
        const f = this.state && this.state.file;
        return Boolean(f && f.isPdf && f.id);
    },

    async onClickSignPdf() {
        const f = this.state && this.state.file;
        if (!f || !f.id) {
            return;
        }
        try {
            const res = await this.signOrm.call(
                "sign.template",
                "create_sign_template_from_ir_attachment_data",
                [f.id]
            );
            this.close();
            if (res && res.id) {
                const act = await this.signOrm.call("sign.template", "go_to_custom_template", [
                    [res.id],
                ]);
                await this.signAction.doAction(act);
            }
        } catch (err) {
            this.signNotification.add(
                (err && err.data && err.data.message) || "Unable to open PDF in Sign.",
                { type: "danger" }
            );
        }
    },
});

patch(Activity.prototype, {
    setup() {
        super.setup(...arguments);
        this.signOrm = useService("orm");
        this.signAction = useService("action");
        this.signNotification = useService("notification");
    },

    async onClickSignSend() {
        const act = this.activity();
        const wizard = await this.signOrm.call("mail.activity", "action_send_sign_request", [
            [act.id],
        ]);
        if (wizard) {
            await this.signAction.doAction(wizard, {
                onClose: () => {
                    this.onActivityChanged(this.thread());
                },
            });
        }
    },

    async onClickSignView() {
        const reqId = this.activity().sign_request_id;
        if (!reqId) {
            return;
        }
        const act = await this.signOrm.call("sign.request", "go_to_document", [[reqId]]);
        if (act) {
            await this.signAction.doAction(act);
        }
    },

    async onClickSignResend() {
        const reqId = this.activity().sign_request_id;
        if (!reqId) {
            return;
        }
        await this.signOrm.call("sign.request", "action_send", [[reqId]]);
        this.signNotification.add("Signature reminder sent.", { type: "success" });
    },

    async onClickSignNow() {
        const reqId = this.activity().sign_request_id;
        if (!reqId) {
            return;
        }
        const act = await this.signOrm.call("sign.request", "go_to_signable_document", [[reqId]]);
        if (act) {
            await this.signAction.doAction(act);
        }
    },
});
