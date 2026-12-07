// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

export class CompleteApprovalActivityActions extends Component {
    static template = "approvals.ApprovalActivityActions";

    props = useProps({
        activity: t.object(),
        onDecided: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.mailStore = useService("mail.store");
        this.state = proxy({ busy: false });
    }

    get approver() {
        return this.props.activity?.approver_id || null;
    }

    get canDecide() {
        const approver = this.approver;
        if (!approver || !approver.id || approver.status !== "pending") {
            return false;
        }
        const currentUserId = this.mailStore?.self_user?.id || user.userId;
        const assigneeId = approver.user_id?.id || this.props.activity?.user_id?.id;
        return Boolean(currentUserId && assigneeId && currentUserId === assigneeId);
    }

    async _submitDecision(methodName, ev) {
        ev.stopPropagation();
        ev.preventDefault();
        const approver = this.approver;
        if (!approver || !approver.id || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call("approval.approver", methodName, [[approver.id]]);
            if (typeof this.props.onDecided === "function") {
                await this.props.onDecided();
            }
        } catch (err) {
            const msg =
                err?.data?.message ||
                err?.message ||
                _t("Unable to record your approval decision.");
            this.notification.add(msg, { type: "danger" });
        } finally {
            this.state.busy = false;
        }
    }

    async onClickApprove(ev) {
        await this._submitDecision("action_approve", ev);
    }

    async onClickRefuse(ev) {
        await this._submitDecision("action_refuse", ev);
    }
}
