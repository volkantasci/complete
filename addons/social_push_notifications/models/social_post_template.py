# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from markupsafe import Markup, escape
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval

DEFAULT_VISITOR_DOMAIN = "[['has_push_notifications', '!=', False]]"
PUSH_MEDIA_XMLID = "social_push_notifications.social_media_push_notifications"


class SocialPostTemplatePushExtension(models.Model):
    _inherit = "social.post.template"

    push_notification_message = fields.Text(string="Push Notification Message")
    push_notification_title = fields.Char(string="Notification Title")
    push_notification_target_url = fields.Char(string="Target URL")
    push_notification_image = fields.Binary(string="Icon Image")
    has_push_notifications_account = fields.Boolean(
        string="Has Push Notifications Account",
        compute="_compute_push_account_flag",
        store=True,
    )
    display_push_notifications_preview = fields.Boolean(
        string="Display Push Notifications Preview",
        compute="_compute_push_preview_display",
    )
    push_notifications_preview = fields.Html(
        string="Push Notifications Preview",
        compute="_compute_push_preview_html",
        sanitize=False,
    )
    visitor_domain = fields.Char(
        string="Visitor Domain",
        default=DEFAULT_VISITOR_DOMAIN,
        help="Domain of the website visitors that should receive this notification.",
    )
    push_notifications_visitor_count = fields.Integer(
        string="Visitor Count",
        compute="_compute_push_notifications_visitor_count",
    )
    push_notifications_scheduled_date = fields.Datetime("Push Notification Post On", copy=False)

    @api.depends("account_ids.media_type")
    def _compute_push_account_flag(self):
        for record in self:
            record.has_push_notifications_account = any(
                account.media_type == "push_notifications" for account in record.account_ids
            )

    @api.depends("account_ids.media_type")
    def _compute_push_preview_display(self):
        for record in self:
            record.display_push_notifications_preview = any(
                account.media_type == "push_notifications" for account in record.account_ids
            )

    @api.depends(
        "account_ids.media_id.media_type",
        "account_ids.media_type",
        "message",
        "image_ids",
        "is_split_per_media",
        "sandbox_community_message",
        "sandbox_community_image_ids",
        "sandbox_microblog_message",
        "sandbox_microblog_image_ids",
        "sandbox_network_message",
        "sandbox_network_image_ids",
        "sandbox_gallery_message",
        "sandbox_gallery_image_ids",
    )
    def _compute_display_media_previews(self):
        super()._compute_display_media_previews()
        for record in self:
            if record.has_push_notifications_account:
                record.display_empty_preview = False

    @api.model
    def _parse_visitor_domain(self, domain_value):
        fallback = [("has_push_notifications", "!=", False)]
        if isinstance(domain_value, list):
            return domain_value
        raw = str(domain_value or "").strip()
        if not raw:
            return fallback
        try:
            parsed = safe_eval(raw, {"True": True, "False": False})
        except Exception:  # noqa: BLE001 - invalid user domains fall back safely
            return fallback
        return parsed if isinstance(parsed, list) else fallback

    @api.depends("visitor_domain", "account_ids.media_type", "account_ids.website_id")
    def _compute_push_notifications_visitor_count(self):
        Visitor = self.env["website.visitor"].sudo()
        for record in self:
            if not record.has_push_notifications_account:
                record.push_notifications_visitor_count = 0
                continue
            domain = record._parse_visitor_domain(record.visitor_domain)
            websites = record.account_ids.filtered(
                lambda account: account.media_type == "push_notifications"
            ).mapped("website_id")
            if websites:
                domain = [("website_id", "in", websites.ids)] + domain
            try:
                record.push_notifications_visitor_count = Visitor.search_count(domain)
            except Exception:  # noqa: BLE001 - report zero for malformed search domains
                record.push_notifications_visitor_count = 0

    def _get_push_preview_icon_url(self, media, website):
        self.ensure_one()
        if self.push_notification_image:
            if self.id:
                return f"/web/image/social.post/{self.id}/push_notification_image"
            raw = self.push_notification_image
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            return f"data:image/png;base64,{raw}"
        if media and media.image:
            return f"/web/image/social.media/{media.id}/image"
        if website:
            return website._get_notification_request_icon_url()
        return False

    @api.depends(
        "push_notification_title",
        "push_notification_message",
        "push_notification_target_url",
        "push_notification_image",
        "account_ids.website_id",
        "account_ids.website_id.name",
        "account_ids.website_id.domain",
        "account_ids.website_id.notification_request_icon",
    )
    def _compute_push_preview_html(self):
        media = self.env.ref(PUSH_MEDIA_XMLID, raise_if_not_found=False)
        for record in self:
            accounts = record.account_ids.filtered(
                lambda account: account.media_type == "push_notifications"
            )
            website = accounts.mapped("website_id")[:1]
            title = (
                record.push_notification_title
                or (website.name if website else "")
                or _("Notification")
            ).strip()
            message = (record.push_notification_message or "").strip()
            target = (record.push_notification_target_url or "").strip()
            icon_url = record._get_push_preview_icon_url(media, website)
            origin = ""
            if website and website.domain:
                origin = website.domain
            else:
                origin = (
                    self.env["ir.config_parameter"].sudo().get_str("web.base.url") or ""
                )
            icon_html = (
                Markup('<img src="%s" alt="Notification icon" class="o_social_push_preview_icon"/>')
                % escape(icon_url)
                if icon_url
                else Markup(
                    '<span class="o_social_push_preview_icon '
                    'o_social_push_preview_icon_placeholder">'
                    '<i class="oi" data-icon="notifications" title="Notification"/></span>'
                )
            )
            target_html = (
                Markup('<div class="o_social_push_preview_target">%s</div>') % escape(target)
                if target
                else Markup("")
            )
            record.push_notifications_preview = Markup(
                '<div class="o_social_push_preview">'
                '<div class="o_social_push_preview_desktop">'
                '<div class="o_social_push_preview_card">'
                '<div class="o_social_push_preview_icon_box">%s</div>'
                '<div class="o_social_push_preview_content">'
                '<div class="o_social_push_preview_title">%s</div>'
                '<div class="o_social_push_preview_message">%s</div>'
                "%s"
                "</div>"
                "</div>"
                '<div class="o_social_push_preview_origin">%s</div>'
                "</div>"
                '<div class="o_social_push_preview_taskbar">'
                '<span class="o_social_push_preview_taskbar_dot"></span>'
                '<span class="o_social_push_preview_taskbar_dot"></span>'
                '<span class="o_social_push_preview_taskbar_dot"></span>'
                "</div>"
                "</div>"
            ) % (
                icon_html,
                escape(title),
                escape(message),
                target_html,
                escape(origin),
            )

    @api.constrains("account_ids", "push_notification_message")
    def _check_push_notification_message(self):
        for record in self:
            if record.has_push_notifications_account and not (
                record.push_notification_message or ""
            ).strip():
                raise ValidationError(
                    _("Please enter a message for the push notification.")
                )

    @api.constrains(
        "message",
        "image_ids",
        "is_split_per_media",
        "push_notification_message",
        "account_ids",
    )
    def _check_post_content(self):
        for record in self:
            if record.is_split_per_media:
                continue
            has_text = bool((record.message or "").strip())
            has_images = bool(record.image_ids)
            has_push = record.has_push_notifications_account and bool(
                (record.push_notification_message or "").strip()
            )
            if not has_text and not has_images and not has_push:
                raise ValidationError(
                    _("Please enter a post message or attach at least one image.")
                )
