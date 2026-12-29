# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import hashlib
import hmac

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.http import request

from .social_media import SANDBOX_MEDIA_TYPES


class CompleteSocialAccount(models.Model):
    _name = "social.account"
    _description = "Social Account"
    _order = "id asc"

    def _default_company_id(self):
        if request and hasattr(request, "session") and "social_company_id" in request.session:
            session_company = request.session.get("social_company_id")
            return session_company or False
        return self.env.company.id

    name = fields.Char("Name", required=True)
    social_account_handle = fields.Char("Handle / Short Name")
    active = fields.Boolean("Active", default=True)
    media_id = fields.Many2one(
        "social.media",
        string="Social Media",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )
    media_type = fields.Selection(related="media_id.media_type", store=True, readonly=True)
    has_livechat = fields.Boolean(related="media_id.has_livechat", readonly=True)
    user_link = fields.Char("Profile Link", compute="_compute_user_link")
    stats_link = fields.Char("Insights Link", compute="_compute_stats_link")
    image = fields.Image(string="Avatar", max_width=128, max_height=128, readonly=True)
    is_media_disconnected = fields.Boolean("Disconnected", default=False)

    audience = fields.Integer("Audience", readonly=True, default=0)
    audience_trend = fields.Float("Audience Trend", digits=(3, 0), readonly=True, default=0.0)
    engagement = fields.Integer("Engagement", readonly=True, default=0)
    engagement_trend = fields.Float("Engagement Trend", digits=(3, 0), readonly=True, default=0.0)
    stories = fields.Integer("Stories", readonly=True, default=0)
    stories_trend = fields.Float("Stories Trend", digits=(3, 0), readonly=True, default=0.0)
    has_trends = fields.Boolean("Has Trends", default=False)
    has_account_stats = fields.Boolean("Has Account Stats", default=True)

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=_default_company_id,
    )
    is_livechat_webhook_registered = fields.Boolean(
        "Livechat Webhook Registered",
        default=False,
    )
    livechat_channel_id = fields.Many2one(
        "im_livechat.channel",
        string="Live Chat Channel",
        ondelete="set null",
        index="btree_not_null",
    )
    livechat_awaiting_discuss_channel_ids = fields.Many2many(
        "discuss.channel",
        string="Awaiting Social Chats",
        compute="_compute_livechat_awaiting_discuss_channels",
    )
    livechat_awaiting_discuss_channel_count = fields.Integer(
        "Awaiting Social Chats Count",
        compute="_compute_livechat_awaiting_discuss_channels",
    )
    sandbox_should_fail = fields.Boolean(
        "Simulate Publish Failure",
        default=False,
        help="Simulate a delivery failure when publishing to this sandbox account.",
    )

    @api.depends("name", "media_id.name")
    def _compute_display_name(self):
        for account in self:
            if account.media_id:
                account.display_name = f"[{account.media_id.name}] {account.name}"
            else:
                account.display_name = account.name or ""

    @api.depends("social_account_handle", "media_type")
    def _compute_user_link(self):
        for account in self:
            if account.media_type in SANDBOX_MEDIA_TYPES:
                slug = (account.social_account_handle or f"account-{account.id}").lstrip("@")
                account.user_link = f"#social-profile/{account.media_type}/{slug}"
            else:
                account.user_link = False

    @api.depends("social_account_handle", "media_type", "has_account_stats")
    def _compute_stats_link(self) -> None:
        for account in self:
            if account.has_account_stats and account.media_type in SANDBOX_MEDIA_TYPES:
                account.stats_link = f"/odoo/social-posts?search_account_id={account.id}"
            else:
                account.stats_link = False

    def _compute_livechat_awaiting_discuss_channels(self):
        DiscussChannel = self.env["discuss.channel"].sudo()
        for account in self:
            channels = DiscussChannel.search(
                [
                    ("livechat_social_account_id", "=", account.id),
                    ("livechat_failure", "=", "no_agent"),
                    ("livechat_end_dt", "=", False),
                ]
            )
            account.livechat_awaiting_discuss_channel_ids = channels
            account.livechat_awaiting_discuss_channel_count = len(channels)

    def _compute_statistics(self):
        """Hook for platform connectors to refresh account metrics."""
        for account in self:
            if account.media_type in SANDBOX_MEDIA_TYPES:
                posts = self.env["social.stream.post"].search([("account_id", "=", account.id)])
                if posts and not account.audience:
                    total_likes = sum(posts.mapped("likes_count"))
                    total_comments = sum(posts.mapped("comments_count"))
                    total_shares = sum(posts.mapped("shares_count"))
                    account.sudo().write(
                        {
                            "audience": max(account.audience, 1000 + len(posts) * 250),
                            "engagement": max(
                                account.engagement,
                                total_likes + total_comments + total_shares,
                            ),
                            "stories": (
                                -1
                                if account.media_type == "sandbox_gallery"
                                else max(account.stories, len(posts))
                            ),
                            "has_trends": True,
                            "has_account_stats": True,
                        }
                    )

    @api.model
    def refresh_statistics(self):
        accounts = self.search([("is_media_disconnected", "=", False)])
        accounts._compute_statistics()
        return accounts._get_social_account_values()

    @api.model
    def fetch_statistics(self):
        accounts = self.search([])
        return accounts._get_social_account_values()

    def _get_social_account_values(self) -> list:
        result = []
        for account in self:
            result.append(
                {
                    "id": account.id,
                    "name": account.name,
                    "display_name": account.display_name,
                    "social_account_handle": account.social_account_handle or "",
                    "media_id": account.media_id.id,
                    "media_name": account.media_id.name,
                    "media_type": account.media_type or "",
                    "is_media_disconnected": account.is_media_disconnected,
                    "audience": account.audience,
                    "audience_trend": round(account.audience_trend),
                    "engagement": account.engagement,
                    "engagement_trend": round(account.engagement_trend),
                    "stories": account.stories,
                    "stories_trend": round(account.stories_trend),
                    "has_trends": account.has_trends,
                    "has_account_stats": account.has_account_stats,
                    "stats_link": account.stats_link or "",
                    "user_link": account.user_link or "",
                    "company_id": account.company_id.id if account.company_id else False,
                }
            )
        return result

    @api.model
    def search_mention_suggestions(self, search_term, media_type=None):
        term = (search_term or "").strip().lower()
        if not term:
            return []
        domain = []
        if media_type:
            domain.append(("media_type", "=", media_type))
        selected_account_ids = self.env.context.get("selected_social_account_ids")
        if selected_account_ids is not None:
            domain.append(("id", "in", list(selected_account_ids)))
        accounts = self.search(domain, limit=15)
        suggestions = []
        for account in accounts:
            handle = (account.social_account_handle or account.name).lstrip("@")
            haystack = f"{account.name} {handle}".lower()
            if term in haystack:
                suggestions.append(
                    {
                        "id": account.id,
                        "name": account.name,
                        "handle": f"@{handle}",
                        "media_type": account.media_type or "",
                        "image_url": (
                            f"/web/image/social.account/{account.id}/image"
                            if account.image
                            else f"/web/image/social.media/{account.media_id.id}/image"
                        ),
                    }
                )
        # Also include local studio community handles for sandbox demonstration
        sandbox_directory = [
            {"id": -1, "name": "Nordic Craft Studio", "handle": "@nordiccraftstudio"},
            {"id": -2, "name": "Nordic Makers Collective", "handle": "@nordicmakers"},
            {"id": -3, "name": "Scandi Design Journal", "handle": "@scandidesign"},
            {"id": -4, "name": "Studio Ceramicists", "handle": "@studioceramics"},
        ]
        if selected_account_ids is not None:
            sandbox_directory = []
        existing_handles = {item["handle"].lower() for item in suggestions}
        for entry in sandbox_directory:
            if (
                entry["handle"].lower() not in existing_handles
                and term in f"{entry['name']} {entry['handle']}".lower()
            ):
                suggestions.append(
                    {
                        **entry,
                        "media_type": media_type or "",
                        "image_url": "/social/static/src/img/demo_avatar_studio.png",
                    }
                )
        return suggestions[:8]

    @api.model
    def _compute_trend(self, value, delta_30d) -> float:
        baseline = value - delta_30d
        if baseline <= 0:
            return 0.0
        return round((delta_30d / baseline) * 100.0, 2)

    def _filter_by_media_types(self, media_types):
        allowed = set(media_types)
        return self.filtered(lambda acc: acc.media_type in allowed)

    def _get_multi_company_error_message(self) -> str:
        names = ", ".join(self.mapped("display_name"))
        return _(
            "The following social accounts belong to a different company and cannot be used: %s",
            names,
        )

    def _action_disconnect_accounts(self, disconnection_info=None) -> bool:
        self.write({"is_media_disconnected": True})
        return True

    def _assert_social_manager(self) -> None:
        if not self.env.user.has_group("social.group_social_manager"):
            raise AccessError(_("Only Social Marketing Managers can manage Live Chat webhooks."))

    def action_register_webhook(self) -> bool:
        self._assert_social_manager()
        self.write({"is_livechat_webhook_registered": True})
        return True

    def action_delete_webhook(self) -> bool:
        self._assert_social_manager()
        self.write({"is_livechat_webhook_registered": False})
        return True

    def action_view_social_need_action(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Awaiting Social Chats"),
            "res_model": "discuss.channel",
            "view_mode": "list,form",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("id", "in", self.livechat_awaiting_discuss_channel_ids.ids)],
            "target": "current",
        }

    def _social_try_lock_message_id(self, message_id) -> bool:
        """Acquire a transaction-scoped advisory lock keyed on (account_id, message_id)."""
        self.ensure_one()
        key_bytes = hashlib.sha256(f"social_msg:{self.id}:{message_id}".encode()).digest()[:8]
        lock_key = int.from_bytes(key_bytes, byteorder="big", signed=True)
        self.env.cr.execute("SELECT pg_try_advisory_xact_lock(%s)", (lock_key,))
        row = self.env.cr.fetchone()
        return bool(row and row[0])

    @api.model
    def _get_attachment_token(self, attachment) -> str:
        attachment_id = attachment.id if hasattr(attachment, "id") else int(attachment)
        secret = self.env["ir.config_parameter"].sudo().get_str("database.secret") or ""
        payload = f"social.attachment:{attachment_id}"
        return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
