/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onMounted, onPatched, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { RelationalModel } from "@web/model/relational_model/relational_model";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanRecord } from "@web/views/kanban/kanban_record";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";

import { AddStreamDialog } from "../dialogs/add_stream_dialog";
import { MediaCarouselDialog } from "../dialogs/media_carousel_dialog";
import { StreamPostCommentsDialog } from "../dialogs/stream_post_comments_dialog";

// -----------------------------------------------------------------------------
// NewContentRefreshBanner
// -----------------------------------------------------------------------------

export class CompleteNewContentBanner extends Component {
    static template = "social.CompleteNewContentBanner";
    props = useProps({
        onClickRefresh: t.function(),
    });
}

// -----------------------------------------------------------------------------
// Feed Account KPI Strip + "+ Add"
// -----------------------------------------------------------------------------

export class CompleteFeedDashboard extends Component {
    static template = "social.CompleteFeedDashboard";
    props = useProps({
        accounts: t.array(t.object()),
        isSocialManager: t.boolean(),
        onAddStream: t.function(),
        onReconnectAccount: t.function(),
        onOpenInsights: t.function(),
    });

    formatCount(value) {
        return Number(value || 0).toLocaleString();
    }
}

export class CompleteFeedKanbanModel extends RelationalModel {
    async load(params = {}) {
        return await super.load(params);
    }
}

export class CompleteFeedKanbanRecord extends KanbanRecord {
    setup() {
        super.setup();
        this.dialog = useService("dialog");
        this.notification = useService("notification");

        onMounted(() => this._hydrateCard());
        onPatched(() => this._hydrateCard());
    }

    _hydrateCard() {
        const root = this.rootRef?.();
        if (!root) {
            return;
        }
        this._renderMediaStrip(root);
    }

    _renderMediaStrip(root) {
        const slot = root.querySelector(".o_social_stream_post_images_slot");
        if (!slot) {
            return;
        }
        const raw = slot.dataset.mediaJson || "[]";
        if (slot.dataset.renderedJson === raw) {
            return;
        }
        slot.dataset.renderedJson = raw;
        let items = [];
        try {
            items = JSON.parse(raw);
        } catch {
            items = [];
        }
        slot.replaceChildren();
        if (!items.length) {
            return;
        }
        const container = document.createElement("div");
        container.className =
            items.length === 1
                ? "o_social_media_strip o_social_media_strip_single"
                : "o_social_media_strip o_social_media_strip_double d-flex gap-1";

        const visible = items.slice(0, 2);
        visible.forEach((item, idx) => {
            const tile = document.createElement("div");
            tile.className = "o_social_media_strip_tile position-relative flex-fill";
            tile.setAttribute("role", "button");

            const img = document.createElement("img");
            img.src = item.thumbnailUrl || item.contentUrl;
            img.alt = _t("Post attachment");
            img.className = "w-100 h-100 object-fit-cover d-block";
            tile.appendChild(img);

            if (idx === 1 && items.length > 2) {
                const badge = document.createElement("span");
                badge.className = "o_social_media_more_overlay";
                badge.textContent = `+${items.length - 2}`;
                tile.appendChild(badge);
            }
            tile.addEventListener("click", (ev) => {
                ev.stopPropagation();
                ev.preventDefault();
                this.dialog.add(MediaCarouselDialog, {
                    title: _t("Post Medias"),
                    items,
                    activeIndex: idx,
                });
            });
            container.appendChild(tile);
        });
        slot.appendChild(container);
    }

    onGlobalClick(ev) {
        const target = ev.target;
        if (!target) {
            return;
        }
        const likeBtn = target.closest('[data-social-action="toggle-like"]');
        if (likeBtn) {
            ev.stopPropagation();
            ev.preventDefault();
            this._onToggleLike(likeBtn);
            return;
        }
        const commentsBtn = target.closest('[data-social-action="open-comments"]');
        if (commentsBtn) {
            ev.stopPropagation();
            ev.preventDefault();
            this._openCommentsDialog();
            return;
        }
        if (
            target.closest(
                "a, button, .o_social_media_strip_tile, .dropdown, .o_kanban_manage_toggle_button"
            )
        ) {
            return;
        }
        this._openCommentsDialog();
    }

    async _onToggleLike(btn) {
        const record = this.props.record;
        const postId = record.resId;
        if (!postId) {
            return;
        }
        const countEl = btn.querySelector(".o_social_like_count");
        const wasLiked = btn.classList.contains("o_social_liked");
        const prevCount = Number(countEl?.textContent || record.data.likes_count || 0);
        const nextLiked = !wasLiked;
        const nextCount = Math.max(0, prevCount + (nextLiked ? 1 : -1));
        btn.classList.toggle("o_social_liked", nextLiked);
        if (countEl) {
            countEl.textContent = String(nextCount);
        }
        try {
            const res = await rpc(`/social/stream_post/${postId}/like`, {});
            if (res.error) {
                throw new Error(res.error);
            }
            btn.classList.toggle("o_social_liked", !!res.user_likes);
            if (countEl) {
                countEl.textContent = String(res.likes_count);
            }
        } catch (err) {
            btn.classList.toggle("o_social_liked", wasLiked);
            if (countEl) {
                countEl.textContent = String(prevCount);
            }
            this.notification.add(err.message || _t("Could not update like."), { type: "danger" });
        }
    }

    _openCommentsDialog() {
        const postId = this.props.record.resId;
        if (!postId) {
            return;
        }
        this.dialog.add(StreamPostCommentsDialog, {
            streamPostId: postId,
            onPostUpdated: () => {
                this.props.record.model.load();
            },
        });
    }
}

// -----------------------------------------------------------------------------
// StreamPostKanbanRenderer
// -----------------------------------------------------------------------------

export class CompleteFeedKanbanRenderer extends KanbanRenderer {
    static components = Object.assign({}, KanbanRenderer.components, {
        KanbanRecord: CompleteFeedKanbanRecord,
    });

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.streamMediaMap = {};
        this._refreshingStreamMap = false;

        onWillStart(async () => {
            await this._loadStreamMediaMap();
        });
        onMounted(() => this._decorateStreamHeaders());
        onPatched(() => this._decorateStreamHeaders());
    }

    async _loadStreamMediaMap() {
        try {
            const rows = await this.orm.searchRead("social.stream", [], ["id", "media_id"]);
            const map = {};
            for (const row of rows) {
                const mediaId = Array.isArray(row.media_id) ? row.media_id[0] : row.media_id;
                if (mediaId) {
                    map[row.id] = mediaId;
                }
            }
            this.streamMediaMap = map;
        } catch {
            // Keep existing map on transient failure
        }
    }

    _decorateStreamHeaders() {
        const root = this.rootRef?.();
        if (!root || !this.props.list.isGrouped) {
            return;
        }
        const groups = this.props.list.groups || [];
        let missingStreamMeta = false;
        for (const group of groups) {
            const streamId = group.value;
            const mediaId = this.streamMediaMap[streamId];
            if (!mediaId) {
                if (streamId) {
                    missingStreamMeta = true;
                }
                continue;
            }
            const colEl = root.querySelector(`.o_kanban_group[data-id="${group.id}"]`);
            if (!colEl) {
                continue;
            }
            const titleEl = colEl.querySelector(".o_kanban_header_title");
            if (!titleEl || titleEl.querySelector(".o_social_stream_header_icon")) {
                continue;
            }
            const img = document.createElement("img");
            img.src = `/web/image/social.media/${mediaId}/image`;
            img.alt = "Social Media";
            img.width = 20;
            img.height = 20;
            img.className = "o_social_stream_header_icon rounded me-2 flex-shrink-0";
            titleEl.prepend(img);
        }
        if (missingStreamMeta && !this._refreshingStreamMap) {
            this._refreshingStreamMap = true;
            this._loadStreamMediaMap()
                .then(() => this._decorateStreamHeaders())
                .finally(() => {
                    this._refreshingStreamMap = false;
                });
        }
    }
}

// -----------------------------------------------------------------------------
// StreamPostKanbanController
// -----------------------------------------------------------------------------

export class CompleteFeedKanbanController extends KanbanController {
    static template = "social.StreamPostKanbanView";
    static components = Object.assign({}, KanbanController.components, {
        Dropdown,
        DropdownItem,
        StreamPostDashboard: CompleteFeedDashboard,
        NewContentRefreshBanner: CompleteNewContentBanner,
    });

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.notification = useService("notification");

        this.socialState = proxy({
            accounts: [],
            isSocialManager: false,
            isRefreshing: false,
            hasNewContent: false,
            statsLoaded: false,
        });

        onWillStart(async () => {
            const [isManager, accounts] = await Promise.all([
                user.hasGroup("social.group_social_manager"),
                this.orm.call("social.account", "fetch_statistics", []),
            ]);
            this.socialState.isSocialManager = isManager;
            this.socialState.accounts = accounts || [];
            this.socialState.statsLoaded = true;
        });
    }

    get hasAccounts() {
        return this.socialState.accounts.length > 0;
    }

    get totalStreamPostsCount() {
        const root = this.model?.root;
        if (!root) {
            return 0;
        }
        if (root.isGrouped && root.groups) {
            return root.groups.reduce((acc, grp) => acc + (grp.count || grp.list?.records?.length || 0), 0);
        }
        return root.records?.length || 0;
    }

    get showEmptyOnboarding() {
        return this.socialState.statsLoaded && this.model.isReady() && this.totalStreamPostsCount === 0;
    }

    async onNewPost() {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("New Social Post"),
            res_model: "social.post",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    async onRefreshStreams() {
        if (this.socialState.isRefreshing) {
            return;
        }
        this.socialState.isRefreshing = true;
        try {
            const [hasNew, updatedAccounts] = await Promise.all([
                this.orm.call("social.stream", "refresh_all", []),
                this.orm.call("social.account", "refresh_statistics", []),
                this.orm.call("social.live.post", "refresh_statistics", []),
            ]);
            if (Array.isArray(updatedAccounts)) {
                this.socialState.accounts = updatedAccounts;
            }
            if (hasNew) {
                this.socialState.hasNewContent = true;
            }
        } catch {
            this.notification.add(
                _t("Some streams could not be refreshed right now. Please try again shortly."),
                { type: "warning" }
            );
        } finally {
            this.socialState.isRefreshing = false;
        }
    }

    async onBannerRefresh() {
        this.socialState.hasNewContent = false;
        await this.model.load();
    }

    onAddStream() {
        if (!this.socialState.isSocialManager && !this.hasAccounts) {
            this.notification.add(
                _t(
                    "No social accounts are connected yet. Please ask a Social Marketing Manager to connect an account."
                ),
                { type: "danger" }
            );
            return;
        }
        this.dialog.add(AddStreamDialog, {
            isSocialManager: this.socialState.isSocialManager,
            onSelectExistingAccount: (account) => {
                this.openAddStreamForm(account);
            },
            onAccountsChanged: async () => {
                const updatedAccounts = await this.orm.call("social.account", "fetch_statistics", []);
                this.socialState.accounts = updatedAccounts || [];
                await this.model.load();
            },
        });
    }

    openAddStreamForm(account) {
        const mediaId = Array.isArray(account.media_id) ? account.media_id[0] : account.media_id;
        this.dialog.add(FormViewDialog, {
            resModel: "social.stream",
            title: _t("Add a Stream"),
            context: {
                default_account_id: account.id,
                default_media_id: mediaId,
            },
            onRecordSaved: async (record) => {
                const streamId = record.resId;
                let hasPosts = false;
                if (streamId) {
                    const rows = await this.orm.read("social.stream", [streamId], [
                        "stream_post_ids",
                    ]);
                    hasPosts = Boolean(rows[0]?.stream_post_ids?.length);
                }
                if (!hasPosts) {
                    this.notification.add(
                        _t(
                            "Stream created! It will appear in your Feed automatically as soon as posts arrive."
                        ),
                        { type: "success" }
                    );
                }
                const updatedAccounts = await this.orm.call(
                    "social.account",
                    "fetch_statistics",
                    []
                );
                this.socialState.accounts = updatedAccounts || [];
                await this.model.load();
            },
        });
    }

    async onReconnectAccount(account) {
        if (!this.socialState.isSocialManager) {
            this.notification.add(
                _t(
                    "You do not have permission to reconnect this social account. Please contact an administrator."
                ),
                { type: "danger" }
            );
            return;
        }
        const action = await this.orm.call("social.media", "action_add_account", [
            [account.media_id],
            account.company_id || false,
        ]);
        if (action) {
            await this.actionService.doAction(action);
        }
    }

    async onOpenInsights(account) {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            name: _t("Social Posts — %(account)s", { account: account.name }),
            res_model: "social.post",
            view_mode: "kanban,calendar,list,form,pivot",
            views: [
                [false, "kanban"],
                [false, "calendar"],
                [false, "list"],
                [false, "form"],
                [false, "pivot"],
            ],
            domain: [["account_ids", "in", [account.id]]],
            target: "current",
        });
    }
}

export const streamPostKanbanView = Object.assign({}, kanbanView, {
    Renderer: CompleteFeedKanbanRenderer,
    Controller: CompleteFeedKanbanController,
    Model: CompleteFeedKanbanModel,
    buttonTemplate: "social.StreamPostKanbanView.Buttons",
});

registry.category("views").add("social_stream_post_kanban_view", streamPostKanbanView);
