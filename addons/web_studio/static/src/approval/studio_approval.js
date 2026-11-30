// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { usePopover } from "@web/core/popover/popover_hook";
import { user } from "@web/core/user";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { ViewButton } from "@web/views/view_button/view_button";

function canRevokeEntry(item, allItems) {
    if (!item.entry) {
        return false;
    }
    if (user.isSystem || (item.entry.user_id && item.entry.user_id[0] === user.userId)) {
        return true;
    }
    const myOrder = Number(item.rule.notification_order || 1);
    return allItems.some(
        (other) =>
            Number(other.rule.notification_order || 1) > myOrder && Boolean(other.rule.can_validate)
    );
}

export class StudioApprovalPopover extends Component {
    static template = "web_studio.StudioApprovalPopover";
    props = useProps({
        model: t.string(),
        resId: t.any().optional(),
        method: t.any().optional(),
        actionId: t.any().optional(),
        inStudio: t.boolean().optional(),
        items: t.array(),
        onChanged: t.function(),
        close: t.function(),
    });

    setup() {
        this.approvalSvc = useService("studio_approval");
        this.state = proxy({
            items: [...(this.props.items || [])],
        });
    }

    get items() {
        return this.state.items || [];
    }

    canRevoke(item) {
        return canRevokeEntry(item, this.items);
    }

    async _reloadItems() {
        const spec = await this.approvalSvc.getSpec(
            this.props.model,
            this.props.method,
            this.props.actionId,
            this.props.resId,
            true
        );
        this.state.items = spec.items || [];
        await this.props.onChanged();
    }

    async onDecide(ruleId, approved) {
        const ok = await this.approvalSvc.decide(
            ruleId,
            this.props.resId,
            approved,
            this.props.model
        );
        if (ok) {
            await this._reloadItems();
        }
    }

    async onRevoke(ruleId) {
        const ok = await this.approvalSvc.revoke(ruleId, this.props.resId, this.props.model);
        if (ok) {
            await this._reloadItems();
        }
    }

    async onOpenKanban() {
        this.props.close();
        await this.approvalSvc.openKanban(
            this.props.model,
            this.props.method,
            this.props.actionId
        );
    }
}

export class StudioApprovalMobileDialog extends Component {
    static template = "web_studio.StudioApprovalMobileDialog";
    props = useProps({
        model: t.string(),
        resId: t.any().optional(),
        method: t.any().optional(),
        actionId: t.any().optional(),
        inStudio: t.boolean().optional(),
        items: t.array(),
        onChanged: t.function(),
        close: t.function(),
    });

    setup() {
        this.approvalSvc = useService("studio_approval");
        this.state = proxy({
            items: [...(this.props.items || [])],
        });
    }

    get items() {
        return this.state.items || [];
    }

    get actionSummary() {
        if (this.props.method) {
            return `method ${this.props.method}`;
        }
        return `action ${this.props.actionId || ""}`;
    }

    canRevoke(item) {
        return canRevokeEntry(item, this.items);
    }

    async _reloadItems() {
        const spec = await this.approvalSvc.getSpec(
            this.props.model,
            this.props.method,
            this.props.actionId,
            this.props.resId,
            true
        );
        this.state.items = spec.items || [];
        await this.props.onChanged();
    }

    async onDecide(ruleId, approved) {
        const ok = await this.approvalSvc.decide(
            ruleId,
            this.props.resId,
            approved,
            this.props.model
        );
        if (ok) {
            await this._reloadItems();
        }
    }

    async onRevoke(ruleId) {
        const ok = await this.approvalSvc.revoke(ruleId, this.props.resId, this.props.model);
        if (ok) {
            await this._reloadItems();
        }
    }
}

export class StudioApprovalBadge extends Component {
    static template = "web_studio.StudioApprovalBadge";
    props = useProps({
        model: t.string(),
        resId: t.any().optional(),
        method: t.any().optional(),
        actionId: t.any().optional(),
        inStudio: t.boolean().optional(),
    });

    setup() {
        this.approvalSvc = useService("studio_approval");
        this.dialogSvc = useService("dialog");
        this.uiSvc = useService("ui");
        this.popover = usePopover(StudioApprovalPopover, { position: "bottom-start" });
        this.state = proxy({
            loading: false,
            items: [],
        });

        onWillStart(async () => {
            await this._loadSpec(this.props, false);
        });
        onWillUpdateProps(async (nextProps) => {
            if (
                nextProps.model !== this.props.model ||
                nextProps.resId !== this.props.resId ||
                nextProps.method !== this.props.method ||
                nextProps.actionId !== this.props.actionId
            ) {
                await this._loadSpec(nextProps, false);
            }
        });
        useBus(this.env.bus, "STUDIO:APPROVAL-UPDATED", async ({ detail }) => {
            if (!detail || !detail.model || detail.model === this.props.model) {
                await this._loadSpec(this.props, true);
            }
        });
    }

    async _loadSpec(props, force) {
        if (!props.model || (!props.method && !props.actionId)) {
            this.state.items = [];
            return;
        }
        this.state.loading = true;
        try {
            const spec = await this.approvalSvc.getSpec(
                props.model,
                props.method,
                props.actionId,
                props.resId,
                force
            );
            this.state.items = spec.items || [];
        } catch {
            this.state.items = [];
        } finally {
            this.state.loading = false;
        }
    }

    get visibleRules() {
        return this.state.items || [];
    }

    get displayedItems() {
        const list = this.visibleRules;
        return list.length > 3 ? list.slice(0, 2) : list;
    }

    get overflowCount() {
        const list = this.visibleRules;
        return list.length > 3 ? list.length - 2 : 0;
    }

    onBadgeClick(ev) {
        if (!this.visibleRules.length) {
            return;
        }
        const refreshCb = async () => {
            await this._loadSpec(this.props, true);
        };
        const commonProps = {
            model: this.props.model,
            resId: this.props.resId,
            method: this.props.method,
            actionId: this.props.actionId,
            inStudio: Boolean(this.props.inStudio),
            items: this.visibleRules,
            onChanged: refreshCb,
        };
        const isMobile =
            (this.uiSvc && this.uiSvc.isSmall) || window.innerWidth < 768;
        if (isMobile) {
            this.dialogSvc.add(StudioApprovalMobileDialog, commonProps);
        } else if (this.popover.isOpen) {
            this.popover.close();
        } else {
            this.popover.open(ev.currentTarget, commonProps);
        }
    }
}

ViewButton.components = {
    ...(ViewButton.components || {}),
    StudioApprovalBadge,
};

patch(ViewButton.prototype, {
    get isInsideStudio() {
        return Boolean(this.env.services && this.env.services.studio && this.env.services.studio.mode);
    },

    get hasStudioApprovalContext() {
        const rec = this.props.record;
        if (!rec || !rec.resModel) {
            return false;
        }
        const params = this.clickParams || {};
        if (params.type !== "object" && params.type !== "action") {
            return false;
        }
        if (!params.name) {
            return false;
        }
        const config = rec.model && rec.model.config;
        const hasRules =
            Boolean(config && config.hasApprovalRules) ||
            Boolean(rec.model && rec.model.hasApprovalRules) ||
            Boolean(this.props.attrs && this.props.attrs.studio_approval);
        // Also enable on Form views where model metadata flagged has_approval_rules
        const fieldsMeta = rec.model && rec.model.root && rec.model.root.fields;
        void fieldsMeta;
        return Boolean(
            hasRules ||
                (rec.model &&
                    rec.model.config &&
                    rec.model.config.resModel === rec.resModel &&
                    this.env.config &&
                    this.env.config.viewType === "form")
        );
    },
});
