# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import uuid
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools.misc import format_date

from .social_media import SANDBOX_MEDIA_TYPES


class CompleteSocialStreamPost(models.Model):
    _name = "social.stream.post"
    _description = "Social Stream Post"
    _order = "published_date desc, id desc"

    message = fields.Text(string="Message")
    author_name = fields.Char(string="Author Name")
    author_avatar_url = fields.Char(string="Author Avatar URL")
    author_link = fields.Char(string="Author Link", compute="_calc_author_link")
    is_author = fields.Boolean(string="Is Author", compute="_calc_is_author")
    post_link = fields.Char(string="Post Link", compute="_calc_post_link")

    stream_id = fields.Many2one(
        "social.stream",
        string="Social Stream",
        ondelete="cascade",
        index="btree_not_null",
    )
    media_id = fields.Many2one(related="stream_id.media_id", readonly=True, store=True)
    media_type = fields.Selection(related="stream_id.media_id.media_type", readonly=True)
    account_id = fields.Many2one(
        related="stream_id.account_id",
        readonly=True,
        store=True,
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="stream_id.company_id",
        store=True,
        readonly=True,
    )
    published_date = fields.Datetime("Published Date", default=fields.Datetime.now)
    formatted_published_date = fields.Char(
        string="Formatted Published Date",
        compute="_calc_formatted_published_date",
    )
    stream_post_attachment_ids = fields.One2many(
        "social.stream.post.attachment",
        "stream_post_id",
        string="Attachments",
    )
    stream_post_content_json = fields.Text(
        string="Media JSON",
        compute="_calc_stream_post_content_json",
    )

    link_title = fields.Text(string="Link Title")
    link_description = fields.Text(string="Link Description")
    link_image_url = fields.Char(string="Link Image URL")
    link_url = fields.Char(string="Link URL")

    # Sandbox / unified engagement & comments storage
    likes_count = fields.Integer("Likes", default=0)
    comments_count = fields.Integer("Comments", default=0)
    shares_count = fields.Integer("Shares", default=0)
    views_count = fields.Integer("Views", default=0)
    user_likes = fields.Boolean("Liked by Account", default=False)
    comments_disabled = fields.Boolean("Comments Disabled", default=False)
    sandbox_comments_json = fields.Text("Comments Data", default="[]")
    live_post_id = fields.Many2one(
        "social.live.post",
        string="Matching Live Post",
        ondelete="set null",
        index="btree_not_null",
    )

    @api.depends("author_name", "account_id", "media_type")
    def _calc_author_link(self) -> None:
        for post in self:
            if post.media_type in SANDBOX_MEDIA_TYPES:
                post.author_link = post.account_id.user_link or "#social-author"
            else:
                post.author_link = False

    @api.depends("author_name", "account_id.name")
    def _calc_is_author(self) -> None:
        for post in self:
            post.is_author = bool(
                post.account_id
                and post.author_name
                and post.author_name.strip().lower() == post.account_id.name.strip().lower()
            )

    @api.depends("media_type", "stream_id")
    def _calc_post_link(self) -> None:
        for post in self:
            if post.media_type in SANDBOX_MEDIA_TYPES:
                post.post_link = f"#social-post/{post.id}"
            else:
                post.post_link = False

    @api.depends("published_date")
    def _calc_formatted_published_date(self) -> None:
        for post in self:
            post.formatted_published_date = self._format_published_date(post.published_date)

    @api.model
    def _format_published_date(self, published_date) -> str:
        if not published_date:
            return ""
        now = fields.Datetime.now()
        delta = now - published_date
        if timedelta(0) <= delta < timedelta(hours=12):
            total_minutes = int(delta.total_seconds() // 60)
            if total_minutes < 1:
                return _("Just now")
            if total_minutes < 60:
                return _("%(minutes)d minutes", minutes=total_minutes)
            hours = total_minutes // 60
            if hours == 1:
                return _("1 hour")
            return _("%(hours)d hours", hours=hours)
        return format_date(self.env, published_date, date_format="MM/dd/yyyy")

    @api.depends(
        "stream_post_attachment_ids.attachment_content_type",
        "stream_post_attachment_ids.content_url",
        "stream_post_attachment_ids.thumbnail_url",
    )
    def _calc_stream_post_content_json(self) -> None:
        for post in self:
            items = [
                {
                    "id": att.id,
                    "contentType": att.attachment_content_type,
                    "contentUrl": att.content_url,
                    "thumbnailUrl": att.thumbnail_url or att.content_url,
                }
                for att in post.stream_post_attachment_ids
            ]
            post.stream_post_content_json = json.dumps(items)

    def _filter_by_media_types(self, media_types):
        allowed = set(media_types)
        return self.filtered(lambda rec: rec.media_type in allowed)

    def _fetch_matching_post(self):
        self.ensure_one()
        return self.live_post_id.post_id if self.live_post_id else self.env["social.post"]

    def _parse_comments(self):
        self.ensure_one()
        try:
            data = json.loads(self.sandbox_comments_json or "[]")
            return data if isinstance(data, list) else []
        except (ValueError, TypeError):
            return []

    def _save_comments(self, comments):
        self.ensure_one()
        total = len(comments) + sum(len(c.get("replies") or []) for c in comments)
        self.sudo().write(
            {
                "sandbox_comments_json": json.dumps(comments),
                "comments_count": total,
            }
        )
        if self.live_post_id:
            self.live_post_id.sudo().write({"comments_count": total})

    def action_toggle_like(self):
        self.ensure_one()
        liked = not self.user_likes
        new_count = max(0, self.likes_count + (1 if liked else -1))
        self.sudo().write({"user_likes": liked, "likes_count": new_count})
        if self.live_post_id:
            self.live_post_id.sudo().write({"likes_count": new_count})
        return {"user_likes": liked, "likes_count": new_count}

    def get_comments_data(self, offset=0, limit=20):
        self.ensure_one()
        comments = self._parse_comments()
        page = comments[offset : offset + limit]
        has_more = (offset + limit) < len(comments)
        return {
            "post": {
                "id": self.id,
                "author_name": self.author_name or self.account_id.name,
                "author_avatar_url": (
                    self.author_avatar_url
                    or (
                        f"/web/image/social.account/{self.account_id.id}/image"
                        if self.account_id.image
                        else "/social/static/src/img/demo_avatar_studio.png"
                    )
                ),
                "account_name": self.account_id.name,
                "account_avatar_url": (
                    f"/web/image/social.account/{self.account_id.id}/image"
                    if self.account_id.image
                    else "/social/static/src/img/demo_avatar_studio.png"
                ),
                "media_id": self.media_id.id,
                "media_type": self.media_type or "",
                "media_name": self.media_id.name or "",
                "formatted_published_date": self.formatted_published_date,
                "post_link": self.post_link or "",
                "message": self.message or "",
                "is_author": self.is_author,
                "link_title": self.link_title or "",
                "link_description": self.link_description or "",
                "link_image_url": self.link_image_url or "",
                "link_url": self.link_url or "",
                "attachments": json.loads(self.stream_post_content_json or "[]"),
                "likes_count": self.likes_count,
                "comments_count": self.comments_count,
                "shares_count": self.shares_count,
                "views_count": self.views_count,
                "user_likes": self.user_likes,
                "comments_disabled": self.comments_disabled,
            },
            "comments": page,
            "has_more": has_more,
            "total": len(comments),
        }

    def add_comment(self, message, parent_comment_id=None, attachment_data=None):
        self.ensure_one()
        text = (message or "").strip()
        if not text and not attachment_data:
            return {"error": _("Please enter a comment or attach an image.")}
        if self.comments_disabled:
            return {"error": _("Comments are disabled for this post.")}

        comments = self._parse_comments()
        author_name = self.account_id.name or self.env.user.name
        avatar_url = (
            f"/web/image/social.account/{self.account_id.id}/image"
            if self.account_id.image
            else "/social/static/src/img/demo_avatar_studio.png"
        )
        new_entry = {
            "id": uuid.uuid4().hex[:10],
            "author_name": author_name,
            "author_avatar_url": avatar_url,
            "message": text,
            "created_label": _("Just now"),
            "likes_count": 0,
            "user_likes": False,
            "is_editable": True,
            "attachment_url": attachment_data or "",
            "replies": [],
        }
        if parent_comment_id:
            for item in comments:
                if item.get("id") == parent_comment_id:
                    item.setdefault("replies", []).append(new_entry)
                    break
        else:
            comments.insert(0, new_entry)
        self._save_comments(comments)
        return {"comment": new_entry, "comments_count": self.comments_count}

    def edit_comment(self, comment_id, message):
        self.ensure_one()
        text = (message or "").strip()
        if not text:
            return {"error": _("Comment text cannot be empty.")}
        comments = self._parse_comments()
        for item in comments:
            if item.get("id") == comment_id:
                item["message"] = text
                self._save_comments(comments)
                return {"ok": True, "comment": item}
            for reply in item.get("replies") or []:
                if reply.get("id") == comment_id:
                    reply["message"] = text
                    self._save_comments(comments)
                    return {"ok": True, "comment": reply}
        return {"error": _("Comment not found.")}

    def delete_comment(self, comment_id):
        self.ensure_one()
        comments = self._parse_comments()
        updated = []
        removed = False
        for item in comments:
            if item.get("id") == comment_id:
                removed = True
                continue
            replies = item.get("replies") or []
            new_replies = [r for r in replies if r.get("id") != comment_id]
            if len(new_replies) != len(replies):
                removed = True
                item["replies"] = new_replies
            updated.append(item)
        if removed:
            self._save_comments(updated)
        return {"ok": removed, "comments_count": self.comments_count}

    def toggle_comment_like(self, comment_id):
        self.ensure_one()
        comments = self._parse_comments()
        for item in comments:
            if item.get("id") == comment_id:
                item["user_likes"] = not item.get("user_likes")
                item["likes_count"] = max(
                    0, int(item.get("likes_count", 0)) + (1 if item["user_likes"] else -1)
                )
                self._save_comments(comments)
                return {
                    "user_likes": item["user_likes"],
                    "likes_count": item["likes_count"],
                }
            for reply in item.get("replies") or []:
                if reply.get("id") == comment_id:
                    reply["user_likes"] = not reply.get("user_likes")
                    reply["likes_count"] = max(
                        0, int(reply.get("likes_count", 0)) + (1 if reply["user_likes"] else -1)
                    )
                    self._save_comments(comments)
                    return {
                        "user_likes": reply["user_likes"],
                        "likes_count": reply["likes_count"],
                    }
        return {"error": _("Comment not found.")}

    def edit_post_message(self, message):
        self.ensure_one()
        text = (message or "").strip()
        if not text:
            return {"error": _("Post message cannot be empty.")}
        self.sudo().write({"message": text})
        return {"ok": True, "message": text}


class CompleteSocialStreamPostAttachment(models.Model):
    _name = "social.stream.post.attachment"
    _description = "Social Stream Post Attachment"

    attachment_content_type = fields.Selection(
        selection=[("image", "Image"), ("video", "Video")],
        string="Content Type",
        default="image",
        required=True,
    )
    content_url = fields.Char("Content URL", required=True, readonly=True)
    stream_post_id = fields.Many2one(
        "social.stream.post",
        string="Stream Post",
        required=True,
        index=True,
        ondelete="cascade",
    )
    thumbnail_url = fields.Char("Thumbnail URL")
