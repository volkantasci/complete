// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
/** @odoo-module */

import { registries } from "@odoo/o-spreadsheet";
import { Component, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";

const { cellPopoverRegistry } = registries;

export class CellCommentPopover extends Component {
    static template = "spreadsheet_edition.CellCommentPopover";

    props = useProps({
        cellPosition: t.object(),
        onClosed: t.function().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.state = proxy({
            messages: [],
            draft: "",
            sending: false,
        });

        onWillStart(async () => {
            await this._loadMessages(this.props.cellPosition);
        });

        onWillUpdateProps(async (nextProps) => {
            await this._loadMessages(nextProps.cellPosition);
        });
    }

    get threadInfo() {
        return (
            this.env.model.getters.getCellCommentThread &&
            this.env.model.getters.getCellCommentThread(this.props.cellPosition)
        );
    }

    get isReadonly() {
        return this.env.model.getters.isReadonly();
    }

    get currentUserAvatar() {
        return user.userId ? `/web/image/res.users/${user.userId}/avatar_128` : "";
    }

    async _loadMessages(pos) {
        const info =
            this.env.model.getters.getCellCommentThread &&
            this.env.model.getters.getCellCommentThread(pos);
        if (!info || !info.threadId) {
            this.state.messages = [];
            return;
        }
        try {
            const rows = await this.orm.searchRead(
                "mail.message",
                [
                    ["model", "=", "spreadsheet.cell.thread"],
                    ["res_id", "=", info.threadId],
                    ["message_type", "=", "comment"],
                ],
                ["id", "body", "author_id", "date"],
                { order: "id asc" }
            );
            this.state.messages = (rows || []).map((r) => ({
                id: r.id,
                text: this._stripHtml(r.body),
                authorId: Array.isArray(r.author_id) ? r.author_id[0] : 0,
                authorName: Array.isArray(r.author_id) ? r.author_id[1] : "",
                dateLabel: this._formatDate(r.date),
            }));
        } catch {
            this.state.messages = [];
        }
    }

    _stripHtml(html) {
        if (!html) {
            return "";
        }
        const div = document.createElement("div");
        div.innerHTML = html;
        return (div.textContent || div.innerText || "").trim();
    }

    _formatDate(dateStr) {
        if (!dateStr) {
            return "";
        }
        try {
            const dt = deserializeDateTime(dateStr);
            return formatDateTime(dt, { format: "MMM d, h:mm a" });
        } catch {
            return dateStr;
        }
    }

    getPartnerAvatar(partnerId) {
        return partnerId ? `/web/image/res.partner/${partnerId}/avatar_128` : this.currentUserAvatar;
    }

    async onSendReply() {
        const text = (this.state.draft || "").trim();
        if (!text || this.state.sending || this.isReadonly) {
            return;
        }
        this.state.sending = true;
        try {
            let threadId = this.threadInfo && this.threadInfo.threadId;
            if (!threadId) {
                const custom = this.env.model.config.custom || {};
                const createVals = {};
                if (custom.threadField && custom.resId) {
                    createVals[custom.threadField] = custom.resId;
                } else if (custom.resModel === "spreadsheet.dashboard" && custom.resId) {
                    createVals.dashboard_id = custom.resId;
                }
                const created = await this.orm.create("spreadsheet.cell.thread", [createVals]);
                threadId = Array.isArray(created) ? created[0] : created;
                this.env.model.dispatch("ADD_COMMENT_THREAD", {
                    ...this.props.cellPosition,
                    threadId,
                });
            }
            await this.orm.call("spreadsheet.cell.thread", "message_post", [[threadId]], {
                body: text,
                message_type: "comment",
                subtype_xmlid: "mail.mt_comment",
            });
            this.state.draft = "";
            await this._loadMessages(this.props.cellPosition);
        } finally {
            this.state.sending = false;
        }
    }

    onDraftInput(ev) {
        this.state.draft = ev.target.value;
    }

    onKeyDown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.onSendReply();
        }
    }

    onOpenAllComments() {
        this.env.openSidePanel("Comments", {});
    }
}

cellPopoverRegistry.add("CellCommentPopover", {
    onOpen: (position) => ({
        isOpen: true,
        props: { cellPosition: position },
        Component: CellCommentPopover,
        cellCorner: "top-right",
    }),
});
