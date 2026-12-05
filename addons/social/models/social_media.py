# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
import hashlib
import hmac

from odoo import _, api, fields, models
from odoo.http import request
from odoo.tools.misc import file_open

SANDBOX_MEDIA_TYPES = (
    "sandbox_community",
    "sandbox_microblog",
    "sandbox_network",
    "sandbox_gallery",
)


class SocialMedia(models.Model):
    _name = "social.media"
    _description = "Social Media"
    _inherit = ["mail.thread"]

    name = fields.Char("Name", required=True, readonly=True, translate=True)
    media_description = fields.Char("Description", readonly=True)
    image = fields.Binary("Image", readonly=True)
    media_type = fields.Selection(
        selection=[
            ("sandbox_community", "Community Page"),
            ("sandbox_microblog", "Microblog"),
            ("sandbox_network", "Pro Network"),
            ("sandbox_gallery", "Photo Gallery"),
        ],
        string="Media Type",
        readonly=True,
    )
    csrf_token = fields.Char(
        "CSRF Token",
        compute="_compute_csrf_token",
        groups=fields.NO_ACCESS,
    )
    account_ids = fields.One2many("social.account", "media_id", string="Social Accounts")
    accounts_count = fields.Integer(
        "Account Count",
        compute="_compute_accounts_count",
    )
    has_streams = fields.Boolean(
        "Streams Enabled",
        default=True,
        required=True,
        readonly=True,
    )
    can_link_accounts = fields.Boolean(
        "Can Link Accounts",
        default=True,
        required=True,
        readonly=True,
    )
    stream_type_ids = fields.One2many("social.stream.type", "media_id", string="Stream Types")
    max_post_length = fields.Integer("Max Post Length", default=0)
    has_livechat = fields.Boolean("Has Livechat", default=False)

    @api.depends("account_ids")
    def _compute_accounts_count(self):
        for media in self:
            media.accounts_count = len(media.account_ids)

    def _compute_csrf_token(self):
        for media in self:
            media.csrf_token = media._get_csrf_token()

    def _get_csrf_token(self):
        self.ensure_one()
        secret = self.env["ir.config_parameter"].sudo().get_str("database.secret") or ""
        message = f"social.media:{self.id}:{self.media_type or ''}"
        return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()

    def _get_webhook_shared_secret(self):
        self.ensure_one()
        secret = self.env["ir.config_parameter"].sudo().get_str("database.secret") or ""
        payload = f"social.webhook:{self.id}:{self.media_type or ''}"
        return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()

    def _get_utm_source(self):
        self.ensure_one()
        utm_source = self.env["utm.source"].sudo().search([("name", "=", self.name)], limit=1)
        if not utm_source:
            utm_source = self.env["utm.source"].sudo().create({"name": self.name})
        return utm_source

    def action_add_account(self, company_id=None):
        self.ensure_one()
        if request and hasattr(request, "session"):
            request.session["social_company_id"] = company_id
        url = self._action_add_account()
        return {
            "type": "ir.actions.client",
            "tag": "social.ConnectAccount",
            "params": {
                "url": url,
                "media_id": self.id,
                "media_type": self.media_type or "",
                "media_name": self.name,
                "company_id": company_id,
            },
        }

    def _action_add_account(self):
        self.ensure_one()
        if self.media_type in SANDBOX_MEDIA_TYPES:
            return f"/social/{self.media_type}/start_auth_process"
        return f"/social/{self.media_type or self.id}/start_auth_process"

    def _create_sandbox_account(self, company_id=None):
        """Create a local sandbox account and default stream for self-contained use."""
        self.ensure_one()
        existing_count = (
            self.env["social.account"]
            .with_context(active_test=False)
            .search_count([("media_id", "=", self.id)])
        )
        suffix = f" #{existing_count + 1}" if existing_count else ""
        base_name = self.env.company.name or _("Studio")
        account_name = f"{base_name}{suffix}"
        handle_slug = "".join(ch.lower() for ch in account_name if ch.isalnum()) or "studio"

        avatar_b64 = False
        try:
            with file_open("social/static/src/img/demo_avatar_studio.png", "rb") as fh:
                avatar_b64 = base64.b64encode(fh.read())
        except FileNotFoundError:
            avatar_b64 = False

        vals = {
            "name": account_name,
            "social_account_handle": f"@{handle_slug}",
            "media_id": self.id,
            "company_id": company_id if company_id is not None else self.env.company.id,
            "image": avatar_b64,
            "audience": 1240 + existing_count * 350,
            "engagement": 210 + existing_count * 45,
            "stories": -1 if self.media_type == "sandbox_gallery" else 28 + existing_count * 6,
            "audience_trend": 12.0,
            "engagement_trend": 16.0,
            "stories_trend": 0.0 if self.media_type == "sandbox_gallery" else 9.0,
            "has_trends": True,
            "has_account_stats": True,
        }
        account = self.env["social.account"].create(vals)
        default_stream_type = self.stream_type_ids[:1]
        if default_stream_type:
            self.env["social.stream"].create(
                {
                    "media_id": self.id,
                    "account_id": account.id,
                    "stream_type_id": default_stream_type.id,
                    "name": f"{default_stream_type.name}: {account.name}",
                }
            )
        return account
