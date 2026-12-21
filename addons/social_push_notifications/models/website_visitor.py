# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo import _, api, fields, models
from odoo.fields import Domain


class WebsiteVisitor(models.Model):
    _inherit = "website.visitor"

    push_subscription_ids = fields.One2many(
        "website.visitor.push.subscription",
        "website_visitor_id",
        string="Push Subscriptions",
    )
    has_push_notifications = fields.Boolean(
        string="Has Push Notifications",
        compute="_compute_push_notification_flag",
        store=True,
        default=False,
    )

    @api.depends("push_subscription_ids")
    def _compute_push_notification_flag(self):
        for visitor in self:
            visitor.has_push_notifications = bool(visitor.push_subscription_ids)

    def _inactive_visitors_domain(self):
        return super()._inactive_visitors_domain() & Domain(
            "has_push_notifications", "=", False
        )

    def _merge_visitor(self, target):
        self.ensure_one()
        subscriptions = self.sudo().push_subscription_ids
        if subscriptions:
            subscriptions.sudo().write({"website_visitor_id": target.id})
        result = super()._merge_visitor(target)
        self.env.add_to_compute(
            self.env["website.visitor"]._fields["has_push_notifications"],
            target.exists(),
        )
        if target.exists():
            target.flush_recordset(["has_push_notifications"])
        return result

    def action_send_push_notification(self) -> dict:
        """Open the push post composer targeted at this visitor."""
        self.ensure_one()
        return self.action_send_push_notifications()

    def action_send_push_notifications(self):
        """Open the push post composer targeted at the selected visitors."""
        if not self:
            return False
        websites = self.mapped("website_id")
        accounts = self.env["social.account"].sudo().search(
            [
                ("media_type", "=", "push_notifications"),
                ("website_id", "in", websites.ids),
            ]
        )
        context = {
            "default_visitor_domain": json.dumps([["id", "in", self.ids]]),
            "default_is_split_per_media": True,
        }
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
