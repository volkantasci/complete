# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import _, api, fields, models
from odoo.tools.misc import format_datetime

from .social_media import SANDBOX_MEDIA_TYPES


class SocialLivePost(models.Model):
    _name = "social.live.post"
    _description = "Social Live Post"
    _order = "scheduled_date ASC NULLS FIRST, id ASC"

    post_id = fields.Many2one(
        "social.post",
        string="Social Post",
        required=True,
        index=True,
        readonly=True,
        ondelete="cascade",
    )
    account_id = fields.Many2one(
        "social.account",
        string="Social Account",
        required=True,
        index=True,
        readonly=True,
        ondelete="cascade",
    )
    account_link = fields.Char(related="account_id.user_link", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="account_id.company_id",
        store=True,
        readonly=True,
    )
    media_id = fields.Many2one(
        "social.media",
        string="Social Media",
        related="account_id.media_id",
        store=True,
        readonly=True,
    )
    media_type = fields.Selection(related="account_id.media_type", readonly=True)

    message = fields.Char("Message", compute="_compute_message")
    image_ids = fields.Many2many(
        "social.post.image",
        string="Attached Images",
        compute="_compute_image_ids",
    )
    live_post_link = fields.Char("Post Link", compute="_compute_live_post_link")
    failure_reason = fields.Text("Failure Reason", readonly=True)
    state = fields.Selection(
        selection=[
            ("ready", "Ready"),
            ("posting", "Posting"),
            ("posted", "Posted"),
            ("failed", "Failed"),
            ("cancel", "Cancelled"),
        ],
        string="Status",
        default="ready",
        required=True,
        readonly=True,
    )

    likes_count = fields.Integer("Likes", default=0)
    comments_count = fields.Integer("Comments", default=0)
    shares_count = fields.Integer("Shares", default=0)
    has_likes = fields.Boolean("Has Likes", compute="_compute_engagement_flags")
    has_comments = fields.Boolean("Has Comments", compute="_compute_engagement_flags")
    has_shares = fields.Boolean("Has Shares", compute="_compute_engagement_flags")

    scheduled_date = fields.Datetime(
        "Scheduled Date",
        compute="_compute_scheduled_date",
        store=True,
    )
    formatted_published_date = fields.Char(
        "Formatted Published Date",
        compute="_compute_formatted_published_date",
    )
    stream_post_ids = fields.One2many(
        "social.stream.post",
        "live_post_id",
        string="Published Feed Posts",
    )

    @api.depends("post_id.display_name", "account_id.display_name")
    def _compute_display_name(self):
        for lp in self:
            lp.display_name = lp.account_id.display_name or _("Live Post")

    def _get_utm_values(self):
        self.ensure_one()
        medium = self.env.ref("social.utm_medium_social_media", raise_if_not_found=False)
        if not medium:
            medium = self.env["utm.medium"].sudo().search([("name", "=", "Social Media")], limit=1)
        if not medium:
            medium = self.env["utm.medium"].sudo().create({"name": "Social Media"})
        source = self.account_id.media_id._get_utm_source() if self.account_id.media_id else False
        return {
            "campaign_id": self.post_id.utm_campaign_id.id or False,
            "medium_id": medium.id,
            "source_id": source.id if source else False,
            "utm_reference": f"social.post,{self.post_id.id}",
        }

    @api.depends(
        "post_id.message",
        "post_id.is_split_per_media",
        "post_id.utm_campaign_id",
        "post_id.sandbox_community_message",
        "post_id.sandbox_microblog_message",
        "post_id.sandbox_network_message",
        "post_id.sandbox_gallery_message",
        "account_id.media_id",
    )
    def _compute_message(self):
        RenderMixin = self.env["mail.render.mixin"].sudo()
        for lp in self:
            raw_msg = lp.post_id._get_effective_message(lp.media_type)
            if raw_msg and lp.post_id.id:
                lp.message = RenderMixin._shorten_links_text(raw_msg, lp._get_utm_values())
            else:
                lp.message = raw_msg or ""

    @api.depends(
        "post_id.image_ids",
        "post_id.is_split_per_media",
        "post_id.sandbox_community_image_ids",
        "post_id.sandbox_microblog_image_ids",
        "post_id.sandbox_network_image_ids",
        "post_id.sandbox_gallery_image_ids",
        "account_id.media_id",
    )
    def _compute_image_ids(self):
        for lp in self:
            lp.image_ids = lp.post_id._get_effective_images(lp.media_type)

    @api.depends("stream_post_ids", "state", "media_type")
    def _compute_live_post_link(self):
        for lp in self:
            if lp.stream_post_ids:
                lp.live_post_link = lp.stream_post_ids[:1].post_link
            elif lp.state == "posted" and lp.media_type in SANDBOX_MEDIA_TYPES:
                lp.live_post_link = f"#social-live-post/{lp.id}"
            else:
                lp.live_post_link = False

    @api.depends("media_type")
    def _compute_engagement_flags(self):
        for lp in self:
            lp.has_likes = True
            lp.has_comments = True
            lp.has_shares = lp.media_type != "sandbox_gallery"

    @api.depends(
        "post_id.is_split_per_media",
        "post_id.scheduled_date",
        "post_id.sandbox_community_scheduled_date",
        "post_id.sandbox_microblog_scheduled_date",
        "post_id.sandbox_network_scheduled_date",
        "post_id.sandbox_gallery_scheduled_date",
        "account_id.media_id",
    )
    def _compute_scheduled_date(self):
        for lp in self:
            per_acc = lp.post_id._get_scheduled_date_per_accounts()
            lp.scheduled_date = per_acc.get(lp.account_id, lp.post_id.scheduled_date) or False

    @api.depends("scheduled_date", "post_id.published_date", "state")
    def _compute_formatted_published_date(self):
        now = fields.Datetime.now()
        for lp in self:
            dt = (
                lp.scheduled_date
                if lp.state == "posting" and lp.scheduled_date
                else (lp.post_id.published_date or lp.scheduled_date)
            )
            if not dt:
                lp.formatted_published_date = ""
                continue
            delta = now - dt
            if timedelta(0) <= delta < timedelta(hours=12):
                minutes = int(delta.total_seconds() // 60)
                if minutes < 1:
                    lp.formatted_published_date = _("Just now")
                elif minutes < 60:
                    lp.formatted_published_date = _("%(m)d minutes ago", m=minutes)
                else:
                    hours = minutes // 60
                    lp.formatted_published_date = (
                        _("1 hour ago") if hours == 1 else _("%(h)d hours ago", h=hours)
                    )
            else:
                lp.formatted_published_date = format_datetime(
                    self.env, dt, dt_format="MMM d, y (hh:mm a)"
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.mapped("post_id")._check_post_completion()
        return records

    def write(self, vals):
        res = super().write(vals)
        if "state" in vals:
            self.mapped("post_id")._check_post_completion()
        return res

    def _filter_by_media_types(self, media_types):
        return self.filtered(lambda lp: lp.media_type in media_types)

    def _post(self):
        """Dispatch live posts. Built-in sandbox accounts publish directly into local streams."""
        Stream = self.env["social.stream"].sudo()
        StreamPost = self.env["social.stream.post"].sudo()
        Attachment = self.env["social.stream.post.attachment"].sudo()
        for lp in self:
            if lp.media_type not in SANDBOX_MEDIA_TYPES:
                lp.write(
                    {
                        "state": "failed",
                        "failure_reason": _(
                            "No connector is installed to dispatch posts for %s.",
                            lp.media_id.name,
                        ),
                    }
                )
                continue
            if lp.account_id.is_media_disconnected or lp.account_id.sandbox_should_fail:
                reason = (
                    _("The connected account authorization has expired. Please reconnect.")
                    if lp.account_id.is_media_disconnected
                    else _(
                        "Simulated delivery error on %(account)s: rate limit exceeded. "
                        "Use Retry once resolved.",
                        account=lp.account_id.display_name,
                    )
                )
                lp.write({"state": "failed", "failure_reason": reason})
                continue

            # Ensure a matching stream exists for this sandbox account and publish a stream post
            stream = Stream.search([("account_id", "=", lp.account_id.id)], limit=1)
            if not stream and lp.media_id.stream_type_ids:
                stream = Stream.with_context(social_skip_initial_fetch=True).create(
                    {
                        "media_id": lp.media_id.id,
                        "account_id": lp.account_id.id,
                        "stream_type_id": lp.media_id.stream_type_ids[:1].id,
                    }
                )
            if stream:
                first_comment = (
                    lp.post_id._get_effective_first_comment(lp.media_type) or ""
                ).strip()
                stream_post = StreamPost.create(
                    {
                        "stream_id": stream.id,
                        "author_name": lp.account_id.name,
                        "author_avatar_url": (
                            f"/web/image/social.account/{lp.account_id.id}/image"
                            if lp.account_id.image
                            else "/social/static/src/img/demo_avatar_studio.png"
                        ),
                        "message": lp.message or "",
                        "published_date": fields.Datetime.now(),
                        "live_post_id": lp.id,
                        "likes_count": 0,
                        "comments_count": 0,
                        "shares_count": 0,
                        "views_count": 1,
                    }
                )
                for img in lp.image_ids:
                    url = f"/web/image/social.post.image/{img.id}/raw"
                    Attachment.create(
                        {
                            "stream_post_id": stream_post.id,
                            "attachment_content_type": "image",
                            "content_url": url,
                            "thumbnail_url": url,
                        }
                    )
                if first_comment:
                    stream_post.add_comment(first_comment)
            lp.write({"state": "posted", "failure_reason": False})

    def action_retry_post(self):
        self.write({"state": "ready", "failure_reason": False})
        self._post()
        return True

    def action_cancel(self):
        self.filtered(lambda lp: lp.state in ("ready", "posting")).write({"state": "cancel"})
        return True

    @api.model
    def refresh_statistics(self):
        live_posts = self.search([("state", "=", "posted")])
        live_posts._refresh_statistics()
        return True

    def _refresh_statistics(self):
        for lp in self:
            if lp.stream_post_ids:
                lp.sudo().write(
                    {
                        "likes_count": sum(lp.stream_post_ids.mapped("likes_count")),
                        "comments_count": sum(lp.stream_post_ids.mapped("comments_count")),
                        "shares_count": sum(lp.stream_post_ids.mapped("shares_count")),
                    }
                )
