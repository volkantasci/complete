// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Component, markup, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { Chatter } from "@mail/chatter/web_portal_project/chatter";
import { PropertiesField } from "@web/views/fields/properties/properties_field";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

export class KnowledgeSidePanels extends Component {
    static template = "knowledge.SidePanels";
    static components = { PropertiesField, Chatter };

    props = useProps({
        panel: t.string(), // "properties" | "toc" | "comments" | "chatter"
        record: t.object(),
        headings: t.array().optional([]),
        threads: t.array().optional([]),
        activeThreadId: t.any().optional(false),
        initialCommentFilter: t.string().optional("open"),
        isMobile: t.boolean().optional(false),
        onClose: t.function(),
        onSelectHeading: t.function(),
        onSelectThread: t.function(),
        onThreadsChanged: t.function(),
        slots: t.object().optional(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({
            commentFilter: this.props.initialCommentFilter || "open",
            expandedQuotes: {},
            replyDrafts: {},
            postingThreadId: null,
            messagesByThread: {},
            loadingThreads: false,
        });

        onWillStart(() => {
            if (this.props.panel === "comments") {
                return this.loadThreadMessages(this.props.threads);
            }
        });
        onWillUpdateProps((nextProps) => {
            if (nextProps.panel === "comments") {
                this.loadThreadMessages(nextProps.threads);
            }
        });
    }

    get panelTitle() {
        const titles = {
            properties: _t("Properties"),
            toc: _t("Table of Contents"),
            comments: _t("Comments"),
            chatter: _t("Discussions"),
        };
        return titles[this.props.panel] || "";
    }

    get hasPropertiesDefined() {
        const val = this.props.record.data.article_properties;
        return Array.isArray(val) && val.length > 0;
    }

    get canEditProperties() {
        const d = this.props.record.data;
        return Boolean(d.active && d.user_can_write && !d.is_locked && d.parent_id);
    }

    get filteredThreads() {
        const all = this.props.threads || [];
        if (this.state.commentFilter === "open") {
            return all.filter((th) => !th.is_resolved);
        }
        if (this.state.commentFilter === "resolved") {
            return all.filter((th) => th.is_resolved);
        }
        return all;
    }

    async loadThreadMessages(threads) {
        const ids = (threads || []).map((th) => th.id);
        if (!ids.length) {
            this.state.messagesByThread = {};
            return;
        }
        this.state.loadingThreads = true;
        try {
            const messages = await this.orm.searchRead(
                "mail.message",
                [
                    ["model", "=", "knowledge.article.thread"],
                    ["res_id", "in", ids],
                    ["message_type", "=", "comment"],
                ],
                ["id", "res_id", "author_id", "body", "date"],
                { order: "date asc, id asc", limit: 200 }
            );
            const grouped = {};
            for (const msg of messages) {
                if (!msg.body || !msg.body.replace(/<[^>]+>/g, "").trim()) {
                    continue;
                }
                grouped[msg.res_id] = grouped[msg.res_id] || [];
                grouped[msg.res_id].push({
                    id: msg.id,
                    authorId: Array.isArray(msg.author_id) ? msg.author_id[0] : false,
                    authorName: Array.isArray(msg.author_id) ? msg.author_id[1] : _t("User"),
                    bodyMarkup: markup(msg.body),
                    dateLabel: this._formatTime(msg.date),
                });
            }
            this.state.messagesByThread = grouped;
        } finally {
            this.state.loadingThreads = false;
        }
    }

    _formatTime(dateStr) {
        if (!dateStr) {
            return "";
        }
        try {
            const dt = luxon.DateTime.fromSQL(dateStr, { zone: "utc" }).toLocal();
            return dt.toLocaleString(luxon.DateTime.TIME_SIMPLE);
        } catch {
            return dateStr;
        }
    }

    authorAvatarUrl(partnerId) {
        return partnerId
            ? `/web/image/res.partner/${partnerId}/avatar_128`
            : "/mail/static/src/img/smiley/avatar.jpg";
    }

    isQuoteTruncated(text) {
        return Boolean(text && text.length > 52);
    }

    quoteText(thread) {
        const txt = thread.article_anchor_text || "";
        if (this.state.expandedQuotes[thread.id] || txt.length <= 52) {
            return txt;
        }
        return `${txt.slice(0, 52)}...`;
    }

    toggleQuote(threadId) {
        this.state.expandedQuotes[threadId] = !this.state.expandedQuotes[threadId];
    }

    async onToggleResolve(thread) {
        await this.orm.write("knowledge.article.thread", [thread.id], {
            is_resolved: !thread.is_resolved,
        });
        await this.props.onThreadsChanged();
    }

    async onPostReply(thread) {
        const text = (this.state.replyDrafts[thread.id] || "").trim();
        if (!text) {
            return;
        }
        this.state.postingThreadId = thread.id;
        try {
            // Detect @mentions matching partner names
            const mentionMatches = [...text.matchAll(/@([\w .'-]{2,40})/g)].map((m) => m[1].trim());
            const partnerIds = [];
            for (const needle of mentionMatches) {
                const found = await this.orm.search("res.partner", [["name", "ilike", needle]], {
                    limit: 1,
                });
                if (found.length) {
                    partnerIds.push(found[0]);
                }
            }
            const escaped = text
                .replace(/&/g, "&amp;")
                .replace(/</g, "&lt;")
                .replace(/>/g, "&gt;")
                .replace(/\n/g, "<br/>");
            await this.orm.call("knowledge.article.thread", "message_post", [[thread.id]], {
                body: `<p>${escaped}</p>`,
                partner_ids: partnerIds,
            });
            this.state.replyDrafts[thread.id] = "";
            await this.loadThreadMessages(this.props.threads);
        } finally {
            this.state.postingThreadId = null;
        }
    }

    onReplyKeydown(ev, thread) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.onPostReply(thread);
        }
    }

    onAddFirstProperty() {
        this.props.record.model.bus.trigger("PROPERTY_FIELD:EDIT", { editable: true });
    }
}
