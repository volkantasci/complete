# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import fields, models


class SocialAccountPushExtension(models.Model):
    _inherit = "social.account"

    website_id = fields.Many2one(
        "website",
        string="Website",
        index=True,
        ondelete="set null",
        help="Website whose visitors receive push notifications from this account.",
    )

    def _compute_statistics(self):
        super()._compute_statistics()
        Subscription = self.env["website.visitor.push.subscription"].sudo()
        for account in self:
            if account.media_type == "push_notifications" and account.website_id:
                count = Subscription.search_count(
                    [("website_visitor_id.website_id", "=", account.website_id.id)]
                )
                account.sudo().write({"audience": count})
