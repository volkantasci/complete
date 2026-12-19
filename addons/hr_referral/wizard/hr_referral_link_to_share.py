# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from urllib.parse import quote

from odoo import api, fields, models


class HrReferralLinkToShare(
    models.TransientModel,
):
    _name = "hr.referral.link.to.share"
    _description = "Share Referral Link"

    job_id = fields.Many2one("hr.job", string="Job Position", required=True)
    channel = fields.Selection(
        selection=[
            ("direct", "Direct"),
            ("facebook", "Facebook"),
            ("twitter", "X"),
            ("linkedin", "LinkedIn"),
        ],
        string="Channel",
        default="direct",
        required=True,
    )
    url = fields.Char(string="Link", compute="_compute_url")

    @api.depends("job_id", "channel")
    def _compute_url(self):
        for wizard in self:
            if not wizard.job_id:
                wizard.url = ""
                continue
            short_url = wizard.job_id.get_referral_link(wizard.channel)
            encoded = quote(short_url or "", safe="")
            if wizard.channel == "facebook":
                wizard.url = (
                    "https://www.facebook.com/sharer/sharer.php?u=" + encoded
                )
            elif wizard.channel == "twitter":
                wizard.url = "https://twitter.com/intent/tweet?url=" + encoded
            elif wizard.channel == "linkedin":
                wizard.url = (
                    "https://www.linkedin.com/sharing/share-offsite/?url=" + encoded
                )
            else:
                wizard.url = short_url
