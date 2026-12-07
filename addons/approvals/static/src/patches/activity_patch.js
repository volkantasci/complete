// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Activity } from "@mail/core/web/activity";
import { ActivityListPopoverItem } from "@mail/core/web/activity_list_popover_item";
import { patch } from "@web/core/utils/patch";

import { CompleteApprovalActivityActions } from "../components/approval_activity_actions";

patch(Activity, {
    components: {
        ...Activity.components,
        CompleteApprovalActivityActions,
    },
});

patch(Activity.prototype, {
    async onApprovalDecision() {
        const thread = typeof this.thread === "function" ? this.thread() : this.thread;
        if (typeof this.onActivityChanged === "function") {
            await this.onActivityChanged(thread);
        } else if (typeof this.props?.onActivityChanged === "function") {
            await this.props.onActivityChanged(thread);
        }
        if (typeof this.reloadParentView === "function") {
            await this.reloadParentView();
        } else if (typeof this.props?.reloadParentView === "function") {
            await this.props.reloadParentView();
        }
    },
});

patch(ActivityListPopoverItem, {
    components: {
        ...ActivityListPopoverItem.components,
        CompleteApprovalActivityActions,
    },
});

patch(ActivityListPopoverItem.prototype, {
    get hasMarkDoneButton() {
        return super.hasMarkDoneButton && !this.activity()?.approver_id;
    },

    get hasEditButton() {
        return super.hasEditButton && !this.activity()?.approver_id;
    },

    async onApprovalDecision() {
        if (typeof this.onActivityChanged === "function") {
            await this.onActivityChanged();
        } else if (typeof this.props?.onActivityChanged === "function") {
            await this.props.onActivityChanged();
        }
        if (typeof this.reloadParentView === "function") {
            await this.reloadParentView();
        } else if (typeof this.props?.reloadParentView === "function") {
            await this.props.reloadParentView();
        }
        if (typeof this.close === "function") {
            this.close();
        } else if (typeof this.props?.close === "function") {
            this.props.close();
        }
    },
});
