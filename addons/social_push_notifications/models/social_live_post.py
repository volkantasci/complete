# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import logging

from odoo import _, api, fields, models
from odoo.addons.mail.tools.web_push import DeviceUnreachableError, push_to_end_point
from requests import Session

_logger = logging.getLogger(__name__)

PUSH_BATCH_PARAM = "social_push_notifications.batch_size"


class PushSocialLivePost(models.Model):
    _inherit = "social.live.post"

    last_push_subscription_id = fields.Integer(
        string="Last Push Subscription",
        readonly=True,
        copy=False,
    )
    push_notification_title = fields.Char(
        related="post_id.push_notification_title",
        readonly=True,
    )
    push_notification_message = (
        fields.Text(related="post_id.push_notification_message", readonly=True)
    )
    push_notification_target_url = fields.Char(
        related="post_id.push_notification_target_url",
        readonly=True,
    )
    push_notification_image = fields.Binary(
        related="post_id.push_notification_image",
        readonly=True,
    )

    @api.depends(
        "post_id.is_split_per_media",
        "post_id.scheduled_date",
        "post_id.sandbox_community_scheduled_date",
        "post_id.sandbox_microblog_scheduled_date",
        "post_id.sandbox_network_scheduled_date",
        "post_id.sandbox_gallery_scheduled_date",
        "post_id.push_notifications_scheduled_date",
        "account_id.media_id",
    )
    def _compute_scheduled_date(self):
        super()._compute_scheduled_date()

    def _post(self):
        push_live_posts = self.filtered(
            lambda lp: lp.media_type == "push_notifications"
        )
        other_live_posts = self - push_live_posts
        if other_live_posts:
            super(PushSocialLivePost, other_live_posts)._post()
        for live_post in push_live_posts:
            if live_post.state not in ("posted", "failed", "cancel"):
                live_post.write({"state": "ready"})
        return True

    def _get_push_payload(self, base_url):
        self.ensure_one()
        post = self.post_id
        website = self.account_id.website_id
        title = (
            self.push_notification_title
            or (website.name if website else "")
            or _("Notification")
        ).strip()
        body = (self.push_notification_message or post.message or "").strip()
        target_url = (self.push_notification_target_url or "").strip() or "/"
        icon_url = ""
        if post.push_notification_image:
            icon_url = f"{base_url}/web/image/social.post/{post.id}/push_notification_image"
        elif self.account_id.media_id:
            icon_url = (
                f"{base_url}/web/image/social.media/{self.account_id.media_id.id}/image"
            )
        return {
            "title": title,
            "body": body,
            "icon": icon_url,
            "url": target_url,
            "tag": f"social-post-{post.id}",
        }

    def _get_push_subscription_domain(self, website):
        self.ensure_one()
        post = self.post_id
        domain = post._parse_visitor_domain(post.visitor_domain)
        if website:
            domain = [("website_id", "=", website.id)] + domain
        try:
            visitors = self.env["website.visitor"].sudo().search(domain)
        except Exception:  # noqa: BLE001 - malformed visitor domains reach nobody
            visitors = self.env["website.visitor"].sudo().browse()
        return [("website_visitor_id", "in", visitors.ids)]

    def _post_push_notifications(self) -> bool:
        IrParams = self.env["ir.config_parameter"].sudo()
        Subscription = self.env["website.visitor.push.subscription"].sudo()
        batch_size = IrParams.get_int(PUSH_BATCH_PARAM, 100) or 100
        for live_post in self:
            if live_post.media_type != "push_notifications":
                continue
            website = live_post.account_id.website_id
            if not website or not website.enable_push_notifications:
                live_post.write(
                    {
                        "state": "posted",
                        "failure_reason": _(
                            "Push notifications are disabled for this website."
                        ),
                    }
                )
                continue
            live_post.write({"state": "posting"})
            vapid_private_key, vapid_public_key = IrParams._get_vapid_keys()
            base_url = (
                IrParams.get_str("web.base.url") or "http://localhost"
            ).rstrip("/")
            subscription_domain = live_post._get_push_subscription_domain(website)
            payload = json.dumps(live_post._get_push_payload(base_url))
            session = Session()
            last_id = live_post.last_push_subscription_id or 0
            while True:
                subscriptions = Subscription.search(
                    subscription_domain + [("id", ">", last_id)],
                    order="id asc",
                    limit=batch_size,
                )
                if not subscriptions:
                    break
                batch_last_id = subscriptions[-1].id
                for subscription_record in subscriptions:
                    subscription_id = subscription_record.id
                    try:
                        push_to_end_point(
                            base_url=base_url,
                            device={
                                "id": subscription_id,
                                "endpoint": subscription_record.endpoint,
                                "keys": subscription_record.keys,
                            },
                            payload=payload,
                            vapid_private_key=vapid_private_key,
                            vapid_public_key=vapid_public_key,
                            session=session,
                        )
                    except DeviceUnreachableError:
                        subscription_record.unlink()
                    except Exception as exc:  # noqa: BLE001 - keep cron working per endpoint
                        _logger.warning(
                            "Push notification delivery failed for %s: %s",
                            subscription_record.endpoint,
                            exc,
                        )
                    live_post.write({"last_push_subscription_id": subscription_id})
                last_id = batch_last_id
                live_post.write({"last_push_subscription_id": last_id})
                if len(subscriptions) < batch_size:
                    break
            live_post.write({"state": "posted", "failure_reason": False})
        return True
