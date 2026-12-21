# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo import api, fields, models


class WebsiteVisitorPushSubscriptionRecord(models.Model):
    _name = "website.visitor.push.subscription"
    _description = "Website Visitor Push Subscription"
    _rec_name = "endpoint"

    endpoint = fields.Char(string="Endpoint", required=True, readonly=True)
    keys = fields.Char(string="Browser Keys", required=True, readonly=True)
    website_visitor_id = fields.Many2one(
        "website.visitor",
        string="Website Visitor",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )

    _endpoint_unique = models.Constraint(
        "unique(endpoint)",
        "A browser push endpoint can only be registered once.",
    )

    def _sync_visitor_push_flags(self, visitors):
        visitors = visitors.exists()
        if not visitors:
            return
        self.env.add_to_compute(
            self.env["website.visitor"]._fields["has_push_notifications"], visitors
        )
        visitors.flush_recordset(["has_push_notifications"])

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_visitor_push_flags(records.mapped("website_visitor_id"))
        return records

    def write(self, vals):
        previous_visitors = self.mapped("website_visitor_id")
        result = super().write(vals)
        visitors = previous_visitors | self.mapped("website_visitor_id")
        self._sync_visitor_push_flags(visitors)
        return result

    def unlink(self):
        visitors = self.mapped("website_visitor_id")
        result = super().unlink()
        self._sync_visitor_push_flags(visitors)
        return result
