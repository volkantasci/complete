# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models


class Website(models.Model):
    _inherit = "website"

    enable_push_notifications = fields.Boolean(
        string="Push Notifications",
        default=False,
        help="Let visitors opt in to browser push notifications for this website.",
    )
    notification_request_title = fields.Char(
        string="Notification Request Title",
        translate=True,
    )
    notification_request_body = fields.Text(
        string="Notification Request Body",
        translate=True,
    )
    notification_request_delay = fields.Integer(
        string="Notification Request Delay",
        default=3,
        help="Seconds to wait before showing the browser notification opt-in prompt.",
    )
    notification_request_icon = fields.Binary(string="Notification Request Icon")

    @api.model_create_multi
    def create(self, vals_list):
        created_websites = super().create(vals_list)
        created_websites._create_push_accounts()
        return created_websites

    def _create_push_accounts(self) -> "models.BaseModel":
        media = self.env.ref(
            "social_push_notifications.social_media_push_notifications",
            raise_if_not_found=False,
        )
        Account = self.env["social.account"].sudo()
        if not media:
            return Account
        accounts = Account
        for website in self:
            existing = Account.with_context(active_test=False).search(
                [("media_id", "=", media.id), ("website_id", "=", website.id)],
                limit=1,
            )
            if existing:
                accounts |= existing
                continue
            handle = f"@{website.domain}" if website.domain else f"@website-{website.id}"
            accounts |= Account.create(
                {
                    "name": website.name or _("My Website"),
                    "social_account_handle": handle,
                    "media_id": media.id,
                    "company_id": website.company_id.id,
                    "website_id": website.id,
                }
            )
        return accounts

    def _get_notification_request_icon_url(self):
        self.ensure_one()
        if self.notification_request_icon:
            return f"/web/image/website/{self.id}/notification_request_icon"
        return False

    def _get_push_notification_config(self):
        self.ensure_one()
        return {
            "enabled": bool(self.enable_push_notifications),
            "enable_push_notifications": bool(self.enable_push_notifications),
            "title": self.notification_request_title or "",
            "notification_request_title": self.notification_request_title or "",
            "body": self.notification_request_body or "",
            "notification_request_body": self.notification_request_body or "",
            "delay": self.notification_request_delay,
            "notification_request_delay": self.notification_request_delay,
            "icon_url": self._get_notification_request_icon_url() or "",
            "notification_request_icon": self._get_notification_request_icon_url() or "",
            "website_id": self.id,
            "website_name": self.name,
        }
