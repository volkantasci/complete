# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, models


class SocialPostPushExtension(models.Model):
    _inherit = "social.post"

    @api.model
    def _scheduled_date_fields(self) -> dict:
        return {
            **super()._scheduled_date_fields(),
            "push_notifications": "push_notifications_scheduled_date",
        }

    def _get_scheduled_date_per_accounts(self) -> dict:
        result = super()._get_scheduled_date_per_accounts()
        if self.is_split_per_media:
            for account in self.account_ids:
                if account.media_type == "push_notifications" and not result.get(account):
                    result[account] = (
                        self.push_notifications_scheduled_date or self.scheduled_date or False
                    )
        return result

    @api.depends(
        "is_split_per_media",
        "scheduled_date",
        "account_ids.media_id.media_type",
        "sandbox_community_scheduled_date",
        "sandbox_microblog_scheduled_date",
        "sandbox_network_scheduled_date",
        "sandbox_gallery_scheduled_date",
        "push_notifications_scheduled_date",
    )
    def _calc_has_scheduled_date(self):
        super()._calc_has_scheduled_date()

    @api.depends(
        "is_split_per_media",
        "scheduled_date",
        "published_date",
        "account_ids.media_id.media_type",
        "sandbox_community_scheduled_date",
        "sandbox_microblog_scheduled_date",
        "sandbox_network_scheduled_date",
        "sandbox_gallery_scheduled_date",
        "push_notifications_scheduled_date",
    )
    def _calc_calendar_dates(self):
        super()._calc_calendar_dates()

    def _action_post(self):
        result = super()._action_post()
        cron = self.env.ref("social.ir_cron_post_scheduled", raise_if_not_found=False)
        if cron:
            for post in self:
                pending = post.live_post_ids.filtered(
                    lambda lp: lp.media_type == "push_notifications"
                    and lp.state in ("ready", "posting")
                )
                if pending:
                    cron._trigger()
                    break
        return result

    @api.model
    def _cron_publish_scheduled(self) -> bool:
        result = super()._cron_publish_scheduled()
        live_posts = self.env["social.live.post"].sudo().search(
            [
                ("media_type", "=", "push_notifications"),
                ("state", "in", ("ready", "posting")),
            ],
            order="id asc",
        )
        for live_post in live_posts:
            live_post._post_push_notifications()
        return result
