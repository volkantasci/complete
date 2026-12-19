# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, models


class LinkTracker(models.Model):
    _inherit = "link.tracker"

    @api.model
    def action_open_referral_link_tracker(
        self,
    ):
        user = self.env.user
        is_manager = user.has_group("hr_recruitment.group_hr_recruitment_user") or user.has_group(
            "hr_referral.group_hr_referral_manager"
        )
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("Referral Link Tracker"),
            "res_model": "link.tracker",
            "view_mode": "list,form",
            "search_view_id": self.env.ref("link_tracker.link_tracker_view_search").id,
        }
        if is_manager:
            campaigns = self.env["hr.job"].sudo().search([]).mapped("utm_campaign_id")
            action["domain"] = [("campaign_id", "in", campaigns.ids)]
            action["context"] = {"search_default_groupby_campaign_id": 1}
        else:
            action["domain"] = [("utm_reference", "=", f"res.users,{user.id}")]
            action["context"] = {}
        return action
