# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import _, api, fields, models


class UtmCampaign(models.Model):
    _inherit = "utm.campaign"

    social_push_notification_ids = fields.One2many(
        comodel_name="social.post",
        inverse_name="utm_campaign_id",
        string="Push Notifications",
        domain=[("has_push_notifications_account", "=", True)],
        groups="social.group_social_user",
    )
    social_push_notifications_count = fields.Integer(
        string="Push Notifications Count",
        compute="_compute_push_notification_total",
        groups="social.group_social_user",
    )

    @api.depends("social_push_notification_ids")
    def _compute_push_notification_total(self):
        Post = self.env["social.post"].sudo()
        for campaign in self:
            campaign.social_push_notifications_count = Post.search_count(
                [
                    ("utm_campaign_id", "=", campaign.id),
                    ("has_push_notifications_account", "=", True),
                ]
            )

    def _get_social_push_notifications_domain(self):
        self.ensure_one()
        return [
            ("utm_campaign_id", "=", self.id),
            ("has_push_notifications_account", "=", True),
        ]

    def action_redirect_to_push_notifications(self) -> dict:
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Push Notifications"),
            "res_model": "social.post",
            "view_mode": "kanban,list,form",
            "views": [[False, "kanban"], [False, "list"], [False, "form"]],
            "domain": self._get_social_push_notifications_domain(),
            "context": {"default_utm_campaign_id": self.id},
            "target": "current",
        }

    def action_send_push_notification(self) -> dict:
        self.ensure_one()
        current_company = self.env.company
        accounts = self.env["social.account"].sudo().search(
            [
                ("media_type", "=", "push_notifications"),
                "|",
                ("company_id", "=", False),
                ("company_id", "in", [current_company.id, False]),
            ]
        )
        context = {"default_utm_campaign_id": self.id}
        if accounts:
            context["default_account_ids"] = [(6, 0, accounts.ids)]
        return {
            "type": "ir.actions.act_window",
            "name": _("New Push Notification"),
            "res_model": "social.post",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
            "context": context,
        }
