# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import hmac

from odoo import _, http
from odoo.addons.im_livechat.controllers.messaging_menu import LivechatMessagingMenuController
from odoo.addons.social.models.social_media import SANDBOX_MEDIA_TYPES
from odoo.addons.web.controllers.home import Home
from odoo.fields import Domain
from odoo.http import request
from werkzeug.exceptions import Forbidden, NotFound


class SocialController(http.Controller):
    @http.route(
        "/social/download_attachment/<int:attachment_id>/<string:filename>",
        type="http",
        auth="public",
        methods=["GET"],
        sitemap=False,
    )
    def download_attachment(self, attachment_id, filename, token="", **kwargs):
        if not token:
            raise Forbidden()
        attachment = request.env["ir.attachment"].sudo().browse(attachment_id).exists()
        if not attachment:
            raise NotFound()
        expected = request.env["social.account"].sudo()._get_attachment_token(attachment)
        if not hmac.compare_digest(str(token), str(expected)):
            raise Forbidden()
        raw_val = attachment.raw
        if raw_val is None or raw_val is False:
            raw_bytes = b""
        elif hasattr(raw_val, "read"):
            raw_bytes = raw_val.read()
        else:
            raw_bytes = bytes(raw_val)
        mimetype = attachment.mimetype or "application/octet-stream"
        headers = [
            ("Content-Type", mimetype),
            ("Content-Disposition", f'inline; filename="{filename}"'),
            ("X-Content-Type-Options", "nosniff"),
        ]
        return request.make_response(raw_bytes, headers=headers)

    @http.route(
        "/social/<string:media>/start_auth_process",
        type="http",
        auth="user",
        methods=["GET"],
        sitemap=False,
    )
    def start_auth_process(self, media, **kwargs):
        social_media = request.env["social.media"].search([("media_type", "=", media)], limit=1)
        if not social_media:
            return request.render(
                "social.social_http_authentication_error",
                {"error_message": _("Requested social network could not be found.")},
            )
        if social_media.media_type in SANDBOX_MEDIA_TYPES:
            redirect_url = f"/social/{social_media.media_type}/sandbox_callback"
        else:
            redirect_url = f"/social/{media}/callback"
        return request.render(
            "social.social_http_authentication_redirect",
            {
                "media_name": social_media.name,
                "redirect_url": redirect_url,
            },
        )

    @http.route(
        "/social/<string:media>/sandbox_callback",
        type="http",
        auth="user",
        methods=["GET"],
        sitemap=False,
    )
    def sandbox_callback(self, media, **kwargs):
        if not request.env.user.has_group("social.group_social_manager"):
            return request.render(
                "social.social_http_authentication_error",
                {"error_message": _("Only Social Marketing Managers can connect accounts.")},
            )
        social_media = request.env["social.media"].search([("media_type", "=", media)], limit=1)
        if not social_media or social_media.media_type not in SANDBOX_MEDIA_TYPES:
            return request.render(
                "social.social_http_authentication_error",
                {"error_message": _("Unsupported sandbox social network.")},
            )
        company_id = request.session.get("social_company_id")
        account = social_media._create_sandbox_account(company_id=company_id)
        return request.render(
            "social.social_http_authentication_done",
            {
                "media_name": social_media.name,
                "account_name": account.name,
            },
        )

    @http.route(
        "/social/stream_post/<int:stream_post_id>/comments",
        type="jsonrpc",
        auth="user",
    )
    def get_stream_post_comments(self, stream_post_id, offset=0, limit=20):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.get_comments_data(offset=int(offset), limit=int(limit))

    @http.route(
        "/social/stream_post/<int:stream_post_id>/comment/add",
        type="jsonrpc",
        auth="user",
    )
    def add_stream_post_comment(
        self, stream_post_id, message="", parent_comment_id=None, attachment_data=None
    ):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.add_comment(
            message=message,
            parent_comment_id=parent_comment_id,
            attachment_data=attachment_data,
        )

    @http.route(
        "/social/stream_post/<int:stream_post_id>/comment/edit",
        type="jsonrpc",
        auth="user",
    )
    def edit_stream_post_comment(self, stream_post_id, comment_id, message=""):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.edit_comment(comment_id=comment_id, message=message)

    @http.route(
        "/social/stream_post/<int:stream_post_id>/comment/delete",
        type="jsonrpc",
        auth="user",
    )
    def delete_stream_post_comment(self, stream_post_id, comment_id):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.delete_comment(comment_id=comment_id)

    @http.route(
        "/social/stream_post/<int:stream_post_id>/comment/like",
        type="jsonrpc",
        auth="user",
    )
    def toggle_comment_like(self, stream_post_id, comment_id):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.toggle_comment_like(comment_id=comment_id)

    @http.route(
        "/social/stream_post/<int:stream_post_id>/like",
        type="jsonrpc",
        auth="user",
    )
    def toggle_stream_post_like(self, stream_post_id):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.action_toggle_like()

    @http.route(
        "/social/stream_post/<int:stream_post_id>/edit",
        type="jsonrpc",
        auth="user",
    )
    def edit_stream_post(self, stream_post_id, message=""):
        post = request.env["social.stream.post"].browse(stream_post_id).exists()
        if not post:
            return {"error": _("Stream post not found.")}
        post.check_access("read")
        return post.edit_post_message(message=message)


class SocialHome(Home):
    def _get_allowed_robots_routes(self):
        return [*super()._get_allowed_robots_routes(), "/social/download_attachment"]


class SocialLivechatMessagingMenuController(LivechatMessagingMenuController):
    @staticmethod
    def _social_waiting_channel_ids(env):
        """Elevated lookup of social live-chat channels still waiting for an agent."""
        return (
            env["discuss.channel"]
            .sudo()
            .search(
                [
                    ("channel_type", "=", "livechat"),
                    ("livechat_social_account_id", "!=", False),
                    ("livechat_failure", "=", "no_agent"),
                    ("livechat_end_dt", "=", False),
                    ("livechat_channel_id.user_ids", "in", [env.user.id]),
                ]
            )
            .ids
        )

    def _get_menu_tab_domain(self, tab_id):
        domain = super()._get_menu_tab_domain(tab_id)
        if tab_id == "livechat" and request.env.user.has_group(
            "im_livechat.im_livechat_group_user"
        ):
            waiting_ids = self._social_waiting_channel_ids(request.env)
            if waiting_ids:
                domain |= Domain("id", "in", waiting_ids)
        return domain
