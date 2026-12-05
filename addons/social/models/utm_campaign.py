# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models


class UtmCampaign(models.Model):
    _inherit = "utm.campaign"

    social_post_ids = fields.One2many(
        "social.post",
        "utm_campaign_id",
        string="Social Posts",
        groups="social.group_social_user",
    )
    social_posts_count = fields.Integer(
        "Social Posts Count",
        compute="_compute_social_post_stats",
        groups="social.group_social_user",
    )
    social_engagement = fields.Integer(
        "Engagement",
        compute="_compute_social_post_stats",
        groups="social.group_social_user",
    )

    @api.depends(
        "social_post_ids",
        "social_post_ids.likes_count",
        "social_post_ids.comments_count",
        "social_post_ids.shares_count",
    )
    def _compute_social_post_stats(self):
        for campaign in self:
            posts = campaign.social_post_ids
            campaign.social_posts_count = len(posts)
            campaign.social_engagement = sum(
                post.likes_count + post.comments_count + post.shares_count for post in posts
            )

    def _get_social_posts_domain(self):
        self.ensure_one()
        return [("utm_campaign_id", "=", self.id)]

    def _get_social_media_accounts_domain(self):
        return [
            "|",
            ("company_id", "=", False),
            ("company_id", "=", self.env.company.id),
        ]

    def action_create_new_post(self):
        self.ensure_one()
        accounts = self.env["social.account"].search(self._get_social_media_accounts_domain())
        ctx = {
            "default_utm_campaign_id": self.id,
        }
        if 0 < len(accounts) <= 3:
            ctx["default_account_ids"] = [(6, 0, accounts.ids)]
        return {
            "type": "ir.actions.act_window",
            "name": _("New Social Post"),
            "res_model": "social.post",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
            "context": ctx,
        }

    def action_redirect_to_social_media_posts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Social Posts"),
            "res_model": "social.post",
            "view_mode": "kanban,calendar,list,form,pivot",
            "views": [
                [False, "kanban"],
                [False, "calendar"],
                [False, "list"],
                [False, "form"],
                [False, "pivot"],
            ],
            "domain": self._get_social_posts_domain(),
            "context": {"default_utm_campaign_id": self.id},
            "target": "current",
        }
