/* Copyright 2026 Complete contributors */
/* SPDX-License-Identifier: AGPL-3.0-only */

import { Component, onWillStart, proxy, signal, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useEmojiPicker } from "@web/core/emoji_picker/emoji_picker";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

import { formatSocialPostText } from "../social_formatter";
import { MediaCarouselDialog } from "./media_carousel_dialog";

export class StreamPostCommentsDialog extends Component {
    static template = "social.StreamPostCommentsDialog";
    static components = { Dialog };

    props = useProps({
        close: t.function(),
        streamPostId: t.number(),
        onPostUpdated: t.function().optional(),
    });

    composerRef = signal.ref();
    emojiButtonRef = signal.ref();
    fileInputRef = signal.ref();

    setup() {
        this.dialog = useService("dialog");
        this.notification = useService("notification");

        this.state = proxy({
            loading: true,
            submitting: false,
            post: null,
            comments: [],
            hasMore: false,
            offset: 0,
            newCommentText: "",
            newCommentAttachment: "",
            expandedReplies: {},
            replyingToId: null,
            replyText: "",
            editingCommentId: null,
            editingCommentText: "",
            editingPost: false,
            editingPostText: "",
            openMenuId: null,
        });

        useEmojiPicker(this.emojiButtonRef, {
            onSelect: (emoji) => {
                this.state.newCommentText = `${this.state.newCommentText}${emoji}`;
                const el = this.composerRef();
                if (el) {
                    el.focus();
                }
            },
        });

        onWillStart(async () => {
            await this.fetchComments(0, false);
        });
    }

    get dialogTitle() {
        return this.state.post?.author_name || _t("Post Comments");
    }

    formatText(text) {
        return formatSocialPostText(text);
    }

    async fetchComments(offset = 0, append = false) {
        if (!append) {
            this.state.loading = true;
        }
        try {
            const res = await rpc(`/social/stream_post/${this.props.streamPostId}/comments`, {
                offset,
                limit: 20,
            });
            if (res.error) {
                this.notification.add(res.error, { type: "danger" });
                return;
            }
            this.state.post = res.post;
            if (append) {
                this.state.comments = [...this.state.comments, ...(res.comments || [])];
            } else {
                this.state.comments = res.comments || [];
            }
            this.state.hasMore = !!res.has_more;
            this.state.offset = offset + (res.comments?.length || 0);
        } finally {
            this.state.loading = false;
        }
    }

    async onLoadMore() {
        await this.fetchComments(this.state.offset, true);
    }

    async onTogglePostLike() {
        if (!this.state.post) {
            return;
        }
        const prevLiked = this.state.post.user_likes;
        const prevCount = this.state.post.likes_count;
        this.state.post.user_likes = !prevLiked;
        this.state.post.likes_count = Math.max(0, prevCount + (this.state.post.user_likes ? 1 : -1));
        try {
            const res = await rpc(`/social/stream_post/${this.props.streamPostId}/like`, {});
            if (res.error) {
                throw new Error(res.error);
            }
            this.state.post.user_likes = res.user_likes;
            this.state.post.likes_count = res.likes_count;
            this.props.onPostUpdated?.();
        } catch (err) {
            this.state.post.user_likes = prevLiked;
            this.state.post.likes_count = prevCount;
            this.notification.add(err.message || _t("Could not update like."), { type: "danger" });
        }
    }

    onOpenCarousel(index = 0) {
        const items = this.state.post?.attachments || [];
        if (!items.length) {
            return;
        }
        this.dialog.add(MediaCarouselDialog, {
            title: _t("Post Medias"),
            items,
            activeIndex: index,
        });
    }

    onTriggerFileUpload() {
        const input = this.fileInputRef();
        if (input) {
            input.click();
        }
    }

    onFileSelected(ev) {
        const file = ev.target.files?.[0];
        if (!file) {
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            this.state.newCommentAttachment = reader.result || "";
        };
        reader.readAsDataURL(file);
        ev.target.value = "";
    }

    onClearAttachment() {
        this.state.newCommentAttachment = "";
    }

    onComposerKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.onSubmitComment();
        }
    }

    async onSubmitComment() {
        if (this.state.submitting) {
            return;
        }
        const text = (this.state.newCommentText || "").trim();
        const att = this.state.newCommentAttachment || "";
        if (!text && !att) {
            return;
        }
        this.state.submitting = true;
        try {
            const res = await rpc(`/social/stream_post/${this.props.streamPostId}/comment/add`, {
                message: text,
                attachment_data: att || null,
            });
            if (res.error) {
                this.notification.add(res.error, { type: "danger" });
                return;
            }
            if (res.comment) {
                this.state.comments = [res.comment, ...this.state.comments];
            }
            if (this.state.post && typeof res.comments_count === "number") {
                this.state.post.comments_count = res.comments_count;
            }
            this.state.newCommentText = "";
            this.state.newCommentAttachment = "";
            this.props.onPostUpdated?.();
        } catch (err) {
            this.notification.add(
                err.message || _t("Unable to submit comment right now."),
                { type: "danger" }
            );
        } finally {
            this.state.submitting = false;
        }
    }

    isRepliesExpanded(commentId) {
        return !!this.state.expandedReplies[commentId];
    }

    onToggleReplies(commentId) {
        this.state.expandedReplies[commentId] = !this.state.expandedReplies[commentId];
    }

    onStartReply(commentId) {
        this.state.replyingToId = commentId;
        this.state.replyText = "";
        this.state.expandedReplies[commentId] = true;
    }

    onReplyKeydown(ev, parentId) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.onSubmitReply(parentId);
        }
    }

    async onSubmitReply(parentId) {
        const text = (this.state.replyText || "").trim();
        if (!text || this.state.submitting) {
            return;
        }
        this.state.submitting = true;
        try {
            const res = await rpc(`/social/stream_post/${this.props.streamPostId}/comment/add`, {
                message: text,
                parent_comment_id: parentId,
            });
            if (res.error) {
                this.notification.add(res.error, { type: "danger" });
                return;
            }
            const target = this.state.comments.find((c) => c.id === parentId);
            if (target && res.comment) {
                target.replies = [...(target.replies || []), res.comment];
            }
            if (this.state.post && typeof res.comments_count === "number") {
                this.state.post.comments_count = res.comments_count;
            }
            this.state.replyingToId = null;
            this.state.replyText = "";
            this.props.onPostUpdated?.();
        } catch (err) {
            this.notification.add(err.message || _t("Could not post reply."), { type: "danger" });
        } finally {
            this.state.submitting = false;
        }
    }

    async onToggleCommentLike(comment) {
        const prevLiked = !!comment.user_likes;
        const prevCount = comment.likes_count || 0;
        comment.user_likes = !prevLiked;
        comment.likes_count = Math.max(0, prevCount + (comment.user_likes ? 1 : -1));
        try {
            const res = await rpc(`/social/stream_post/${this.props.streamPostId}/comment/like`, {
                comment_id: comment.id,
            });
            if (res.error) {
                throw new Error(res.error);
            }
            comment.user_likes = res.user_likes;
            comment.likes_count = res.likes_count;
        } catch (err) {
            comment.user_likes = prevLiked;
            comment.likes_count = prevCount;
            this.notification.add(err.message || _t("Could not update reaction."), {
                type: "danger",
            });
        }
    }

    onToggleMenu(key) {
        this.state.openMenuId = this.state.openMenuId === key ? null : key;
    }

    onStartEditPost() {
        this.state.openMenuId = null;
        this.state.editingPost = true;
        this.state.editingPostText = this.state.post?.message || "";
    }

    async onSavePostEdit() {
        const text = (this.state.editingPostText || "").trim();
        if (!text) {
            return;
        }
        const res = await rpc(`/social/stream_post/${this.props.streamPostId}/edit`, {
            message: text,
        });
        if (res.error) {
            this.notification.add(res.error, { type: "danger" });
            return;
        }
        this.state.post.message = res.message;
        this.state.editingPost = false;
        this.props.onPostUpdated?.();
    }

    onStartEditComment(comment) {
        this.state.openMenuId = null;
        this.state.editingCommentId = comment.id;
        this.state.editingCommentText = comment.message || "";
    }

    async onSaveCommentEdit(comment) {
        const text = (this.state.editingCommentText || "").trim();
        if (!text) {
            return;
        }
        const res = await rpc(`/social/stream_post/${this.props.streamPostId}/comment/edit`, {
            comment_id: comment.id,
            message: text,
        });
        if (res.error) {
            this.notification.add(res.error, { type: "danger" });
            return;
        }
        comment.message = text;
        this.state.editingCommentId = null;
    }

    async onDeleteComment(commentId) {
        this.state.openMenuId = null;
        const res = await rpc(`/social/stream_post/${this.props.streamPostId}/comment/delete`, {
            comment_id: commentId,
        });
        if (res.error) {
            this.notification.add(res.error, { type: "danger" });
            return;
        }
        this.state.comments = this.state.comments
            .filter((c) => c.id !== commentId)
            .map((c) => ({
                ...c,
                replies: (c.replies || []).filter((r) => r.id !== commentId),
            }));
        if (this.state.post && typeof res.comments_count === "number") {
            this.state.post.comments_count = res.comments_count;
        }
        this.props.onPostUpdated?.();
    }
}
