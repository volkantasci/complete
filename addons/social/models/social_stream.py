# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import logging
from datetime import timedelta

import requests
from odoo import _, api, fields, models

from .social_media import SANDBOX_MEDIA_TYPES

_logger = logging.getLogger(__name__)


class SocialStreamType(models.Model):
    _name = "social.stream.type"
    _description = "Social Stream Type"

    name = fields.Char("Name", required=True, readonly=True, translate=True)
    stream_type = fields.Char("Stream Type", required=True, readonly=True)
    media_id = fields.Many2one(
        "social.media",
        string="Social Media",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )


class SocialStream(models.Model):
    _name = "social.stream"
    _description = "Social Stream"
    _order = "sequence, id"

    name = fields.Char("Title", translate=True)
    media_id = fields.Many2one(
        "social.media",
        string="Social Media",
        required=True,
        index=True,
        ondelete="cascade",
    )
    media_image = fields.Binary(related="media_id.image", readonly=True)
    sequence = fields.Integer("Sequence", default=10)
    account_id = fields.Many2one(
        "social.account",
        string="Social Account",
        required=True,
        index=True,
        ondelete="cascade",
    )
    stream_type_id = fields.Many2one(
        "social.stream.type",
        string="Type",
        required=True,
        index=True,
        ondelete="cascade",
    )
    stream_type_type = fields.Char(related="stream_type_id.stream_type", readonly=True)
    stream_post_ids = fields.One2many("social.stream.post", "stream_id", string="Posts")
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        related="account_id.company_id",
        store=True,
        readonly=True,
    )
    search_keyword = fields.Char("Keyword / Hashtag")

    @api.onchange("media_id")
    def _onchange_media_id(self):
        for stream in self:
            if stream.media_id:
                if len(stream.media_id.stream_type_ids) == 1:
                    stream.stream_type_id = stream.media_id.stream_type_ids[0]
                elif stream.stream_type_id and stream.stream_type_id.media_id != stream.media_id:
                    stream.stream_type_id = False
                if stream.account_id and stream.account_id.media_id != stream.media_id:
                    stream.account_id = False

    @api.onchange("account_id")
    def _onchange_account_id(self):
        for stream in self:
            if stream.account_id and not stream.media_id:
                stream.media_id = stream.account_id.media_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("media_id") and vals.get("account_id"):
                account = self.env["social.account"].browse(vals["account_id"])
                vals["media_id"] = account.media_id.id
        streams = super().create(vals_list)
        streams._apply_default_name()
        if not self.env.context.get("social_skip_initial_fetch"):
            streams._fetch_stream_data()
        return streams

    def _apply_default_name(self):
        for stream in self:
            if not stream.name:
                if stream.search_keyword and stream.stream_type_id:
                    stream.name = f"{stream.stream_type_id.name}: {stream.search_keyword}"
                elif stream.stream_type_id and stream.account_id:
                    stream.name = f"{stream.stream_type_id.name}: {stream.account_id.name}"
                elif stream.stream_type_id:
                    stream.name = stream.stream_type_id.name

    @api.model
    def refresh_all(self):
        streams = self.search([])
        new_content = False
        for stream in streams:
            try:
                if stream._fetch_stream_data():
                    new_content = True
            except (requests.exceptions.Timeout, TimeoutError) as exc:
                _logger.warning(
                    "Timed out while refreshing social stream %s (%s): %s",
                    stream.id,
                    stream.name,
                    exc,
                )
        return new_content

    def _fetch_stream_data(self):
        """Fetch latest stream posts. Returns True when new posts were inserted."""
        new_content = False
        StreamPost = self.env["social.stream.post"]
        simulate_new = bool(self.env.context.get("social_simulate_new_post"))
        for stream in self:
            if stream.media_id.media_type not in SANDBOX_MEDIA_TYPES:
                continue
            if simulate_new:
                StreamPost.create(
                    {
                        "stream_id": stream.id,
                        "author_name": stream.account_id.name,
                        "author_avatar_url": "/social/static/src/img/demo_avatar_studio.png",
                        "message": _(
                            "Fresh studio dispatch from %(account)s — behind-the-scenes "
                            "craftsmanship update! #studio #craft",
                            account=stream.account_id.name,
                        ),
                        "published_date": fields.Datetime.now(),
                        "likes_count": 7,
                        "comments_count": 1,
                        "shares_count": 2,
                        "views_count": 145,
                    }
                )
                new_content = True
            elif not stream.stream_post_ids and not self.env.context.get(
                "social_allow_empty_stream"
            ):
                # Populate an initial sample post on newly added interactive sandbox streams
                # unless the stream is an explicit keyword search with no hits.
                if (
                    stream.stream_type_type
                    and "keyword" in stream.stream_type_type
                    and (stream.search_keyword or "").lower().startswith("#empty")
                ):
                    continue
                StreamPost.create(
                    {
                        "stream_id": stream.id,
                        "author_name": stream.account_id.name,
                        "author_avatar_url": "/social/static/src/img/demo_avatar_studio.png",
                        "message": _(
                            "Stream connected for %(account)s. New updates and community "
                            "highlights will appear here automatically. #nordiccraft",
                            account=stream.account_id.name,
                        ),
                        "published_date": fields.Datetime.now() - timedelta(minutes=25),
                        "likes_count": 14,
                        "comments_count": 2,
                        "shares_count": 3,
                        "views_count": 320,
                    }
                )
                new_content = True
        return new_content

    @api.model
    def _enforce_url_scheme(self, url):
        if not url:
            return url
        trimmed = url.strip()
        if trimmed.startswith(("http://", "https://", "/", "#")):
            return trimmed
        return f"https://{trimmed}"

    @api.model
    def _assign_demo_owner(self, stream_ids, post_ids, posted_id=False, failed_id=False):
        """Ensure seeded demo streams and posts belong to the default admin user."""
        admin = self.env.ref("base.user_admin", raise_if_not_found=False)
        if not admin:
            return
        if posted_id:
            posted = self.env["social.post"].browse(posted_id).exists()
            if posted:
                posted.with_context(mail_create_nosubscribe=True).message_post(
                    body=_("Message posted")
                )
        if failed_id:
            failed = self.env["social.post"].browse(failed_id).exists()
            if failed:
                failed.with_context(mail_create_nosubscribe=True).message_post(
                    body=_(
                        "Message partially posted. Issues detected: "
                        "[Microblog] Nordic Craft: Failed"
                    )
                )
        if stream_ids:
            self.env.cr.execute(
                "UPDATE social_stream SET create_uid = %s WHERE id IN %s",
                (admin.id, tuple(stream_ids)),
            )
        if post_ids:
            self.env.cr.execute(
                "UPDATE social_post SET create_uid = %s WHERE id IN %s",
                (admin.id, tuple(post_ids)),
            )
            self.env.cr.execute(
                "UPDATE social_account SET create_uid = %s WHERE create_uid = %s",
                (admin.id, self.env.ref("base.user_root").id),
            )
        self.env.invalidate_all()
