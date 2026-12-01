// Copyright 2026 Complete contributors
// SPDX-License-Identifier: AGPL-3.0-only
import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";

export class KnowledgeCommentsPlugin extends Plugin {
    static id = "knowledgeComments";
    static dependencies = ["selection", "dom", "history", "toolbar"];

    resources = {
        toolbar_groups: withSequence(95, { id: "knowledge_comments" }),
        toolbar_items: [
            {
                id: "knowledgeComment",
                groupId: "knowledge_comments",
                namespaces: ["compact", "expanded"],
                commandId: "addKnowledgeComment",
            },
        ],
        user_commands: [
            {
                id: "addKnowledgeComment",
                title: _t("Comment"),
                description: _t("Add an inline comment on selected text"),
                icon: "mode_comment",
                isAvailable: (selection) => this._canComment(selection),
                run: () => this.createCommentOnSelection(),
            },
        ],
    };

    setup() {
        this.addDomListener(this.editable, "click", (ev) => {
            const highlight = ev.target?.closest?.(".o_knowledge_comment_highlight");
            if (highlight && highlight.dataset.threadId) {
                this.config.knowledgeOnSelectCommentThread?.(Number(highlight.dataset.threadId));
            }
        });
    }

    _canComment(selection) {
        if (!selection || selection.isCollapsed) {
            return false;
        }
        const info = this.config.getRecordInfo?.() || {};
        return Boolean(info.resModel === "knowledge.article" && info.resId);
    }

    async createCommentOnSelection() {
        const info = this.config.getRecordInfo?.() || {};
        if (!info.resId) {
            return;
        }
        const domSelection = this.document.getSelection();
        if (!domSelection || domSelection.rangeCount === 0 || domSelection.isCollapsed) {
            return;
        }
        const range = domSelection.getRangeAt(0).cloneRange();
        const anchorText = range.toString().trim();
        if (!anchorText) {
            return;
        }

        const thread = await rpc("/knowledge/thread/create", {
            article_id: info.resId,
            article_anchor_text: anchorText,
        });
        if (!thread || !thread.id) {
            return;
        }

        const makeBeacon = (type) => {
            const span = this.document.createElement("span");
            span.className = "oe_unremovable oe_thread_beacon";
            span.setAttribute("contenteditable", "false");
            span.setAttribute("data-id", String(thread.id));
            span.setAttribute("data-oe-type", type);
            span.setAttribute("data-res_id", String(info.resId));
            span.setAttribute("data-oe-model", "knowledge.article");
            return span;
        };

        const endRange = range.cloneRange();
        endRange.collapse(false);
        endRange.insertNode(makeBeacon("threadBeaconEnd"));

        const startRange = range.cloneRange();
        startRange.collapse(true);
        startRange.insertNode(makeBeacon("threadBeaconStart"));

        this.dependencies.history.addStep();
        this.config.knowledgeOnCommentThreadCreated?.(thread);
    }
}
