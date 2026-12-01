// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const GENERAL_ACCESS_LABELS = {
    write: _t("Can Edit"),
    read: _t("Can Read"),
    none: _t("Members only"),
};

const MEMBER_PERMISSION_LABELS = {
    write: _t("Can Edit"),
    read: _t("Can Read"),
    none: _t("No Access"),
};

export class KnowledgeSharePopover extends Component {
    static template = "knowledge.SharePopover";
    static components = { Dropdown, DropdownItem };

    props = useProps({
        articleId: t.number(),
        close: t.function(),
        onPermissionChanged: t.function().optional(),
        onOpenArticle: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.state = proxy({
            loading: true,
            panel: null,
        });
        onWillStart(() => this.loadPanel());
    }

    async loadPanel() {
        this.state.loading = true;
        try {
            this.state.panel = await this.orm.call(
                "knowledge.article",
                "get_permission_panel_members",
                [[this.props.articleId]]
            );
        } finally {
            this.state.loading = false;
        }
    }

    get generalAccessLabel() {
        return GENERAL_ACCESS_LABELS[this.state.panel?.internal_permission || "none"];
    }

    get workspaceVisibilityLabel() {
        return this.state.panel?.is_article_visible_by_everyone
            ? _t("Everyone")
            : _t("Members only");
    }

    get canEditPermissions() {
        return Boolean(this.state.panel?.is_internal_user && this.state.panel?.user_can_write);
    }

    get showWorkspaceVisibility() {
        const p = this.state.panel;
        return Boolean(
            p &&
            p.is_internal_user &&
            p.is_root &&
            p.category === "workspace" &&
            p.internal_permission !== "none"
        );
    }

    memberPermissionLabel(perm) {
        return MEMBER_PERMISSION_LABELS[perm] || _t("No Access");
    }

    partnerAvatarUrl(partnerId) {
        return `/web/image/res.partner/${partnerId}/avatar_128`;
    }

    async onChangeGeneralAccess(permission) {
        const panel = this.state.panel;
        if (!panel || panel.internal_permission === permission) {
            return;
        }
        const rank = { none: 0, read: 1, write: 2 };
        const willDesync =
            !panel.is_root &&
            !panel.is_desynchronized &&
            rank[permission] < rank[panel.internal_permission];

        const applyChange = async () => {
            await this.orm.call("knowledge.article", "set_internal_permission", [
                [this.props.articleId],
                permission,
            ]);
            await this.loadPanel();
            this.props.onPermissionChanged?.();
        };

        if (willDesync) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Restrict Access"),
                body: _t(
                    "Lowering access on this sub-article stops inheriting permissions from its parent article. Continue?"
                ),
                confirmLabel: _t("Restrict Access"),
                confirm: applyChange,
                cancel: () => {},
            });
        } else {
            await applyChange();
        }
    }

    async onChangeWorkspaceVisibility(visibleToEveryone) {
        await this.orm.call("knowledge.article", "set_is_article_visible_by_everyone", [
            [this.props.articleId],
            visibleToEveryone,
        ]);
        await this.loadPanel();
        this.props.onPermissionChanged?.();
    }

    async onChangeMemberPermission(member, permission) {
        if (member.permission === permission) {
            return;
        }
        const rank = { none: 0, read: 1, write: 2 };
        const willDesync =
            member.based_on &&
            !this.state.panel.is_desynchronized &&
            rank[permission] < rank[member.permission];

        const applyChange = async () => {
            await this.orm.call("knowledge.article", "set_member_permission", [
                [this.props.articleId],
                member.id,
                permission,
            ]);
            await this.loadPanel();
            this.props.onPermissionChanged?.();
        };

        if (willDesync) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Restrict Access"),
                body: _t(
                    "Restricting an inherited member stops synchronizing permissions from the parent article. Continue?"
                ),
                confirmLabel: _t("Restrict Access"),
                confirm: applyChange,
                cancel: () => {},
            });
        } else {
            await applyChange();
        }
    }

    async onRemoveMember(member) {
        const isLeavingSolePrivate =
            member.is_current_user && this.state.panel?.category === "private" && this.state.panel?.is_root;

        const doRemove = async () => {
            const res = await this.orm.call("knowledge.article", "remove_member", [
                [this.props.articleId],
                member.id,
            ]);
            if (res && res.trashed) {
                this.props.close();
                this.props.onPermissionChanged?.({ trashed: true });
                return;
            }
            await this.loadPanel();
            this.props.onPermissionChanged?.();
        };

        if (isLeavingSolePrivate) {
            this.dialog.add(ConfirmationDialog, {
                title: _t("Move to Trash"),
                body: _t("Leaving your sole private article moves it to Trash. Continue?"),
                confirmLabel: _t("Move to Trash"),
                confirm: doRemove,
                cancel: () => {},
            });
        } else {
            await doRemove();
        }
    }

    onRestoreAccess() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Restore Inherited Permissions"),
            body: _t(
                "This sub-article will resume inheriting permissions and members from its parent article. Continue?"
            ),
            confirmLabel: _t("Restore"),
            confirm: async () => {
                await this.orm.call("knowledge.article", "restore_article_access", [
                    [this.props.articleId],
                ]);
                await this.loadPanel();
                this.props.onPermissionChanged?.();
            },
            cancel: () => {},
        });
    }

    async onOpenInviteModal() {
        await this.action.doAction("knowledge.knowledge_invite_action_from_article", {
            additionalContext: { active_id: this.props.articleId },
            onClose: async () => {
                await this.loadPanel();
                this.props.onPermissionChanged?.();
            },
        });
    }

    onNavigateArticle(articleId) {
        this.props.close();
        this.props.onOpenArticle?.(articleId);
    }
}
