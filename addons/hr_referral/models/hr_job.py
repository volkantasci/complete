# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import api, fields, models


class HrJob(models.Model):
    _inherit = "hr.job"

    job_open_date = fields.Date(string="Open Date", default=fields.Date.today)
    utm_campaign_id = (
        fields.Many2one(
            "utm.campaign", string="Referral Campaign", ondelete="restrict"
        )
    )
    max_points = fields.Integer(string="Maximum Points", compute="_compute_max_points")
    direct_clicks = fields.Integer(
        string="Direct Clicks", compute="_compute_referral_clicks"
    )
    facebook_clicks = fields.Integer(
        string="Facebook Clicks", compute="_compute_referral_clicks"
    )
    twitter_clicks = fields.Integer(
        string="X Clicks", compute="_compute_referral_clicks"
    )
    linkedin_clicks = fields.Integer(
        string="LinkedIn Clicks", compute="_compute_referral_clicks"
    )

    def _referral_stage_domain(self, job_ids):
        return [
            ("use_in_referral", "=", True),
            "|",
            ("job_ids", "=", False),
            ("job_ids", "in", job_ids),
        ]

    def _compute_max_points(
        self,
    ):
        jobs = self.filtered(lambda job: job.id)
        stages = self.env["hr.recruitment.stage"].sudo().search(
            self._referral_stage_domain(jobs.ids)
        )
        for job in self:
            total = 0
            for stage in stages:
                if stage.job_ids and job not in stage.job_ids:
                    continue
                if stage.company_id and job.company_id and stage.company_id != job.company_id:
                    continue
                total += stage.points
            job.max_points = total

    def _referral_channel_spec(self, channel):
        """Return the (source xmlid, medium xmlid) pair for a share channel."""
        social = "utm.utm_medium_social_media"
        mapping = {
            "direct": ("utm.utm_source_referral", "utm.utm_medium_direct"),
            "email": ("utm.utm_source_referral", "utm.utm_medium_email"),
            "sms": ("utm.utm_source_referral", "utm.utm_medium_messaging"),
            "facebook": (
                "hr_referral.utm_source_referral_link_facebook",
                social,
            ),
            "twitter": (
                "hr_referral.utm_source_referral_link_twitter",
                social,
            ),
            "linkedin": (
                "hr_referral.utm_source_referral_link_linkedin",
                social,
            ),
        }
        return mapping.get(channel, mapping["direct"])

    def _referral_utm_records(self, channel):
        source_xmlid, medium_xmlid = self._referral_channel_spec(channel)
        utm_mixin = self.env["utm.mixin"]
        source = utm_mixin._utm_ref(source_xmlid)
        medium = utm_mixin._utm_ref(medium_xmlid)
        return source, medium

    def _get_or_create_referral_campaign(self):
        self.ensure_one()
        campaign = self.utm_campaign_id
        if not campaign:
            campaign = self.env["utm.campaign"].sudo().create({"name": self.name})
            self.sudo().write({"utm_campaign_id": campaign.id})
        return campaign

    def _referral_link_target_url(self):
        self.ensure_one()
        if "full_url" in self._fields and self.full_url:
            return self.full_url
        return self.get_base_url() + (self.website_url or "/jobs")

    @api.model
    def _normalize_referral_users(self, users):
        if users is None:
            return self.env.user
        if isinstance(users, models.BaseModel):
            return users
        if isinstance(users, int):
            return self.env["res.users"].browse(users)
        if isinstance(users, (list, tuple)):
            if not users:
                return self.env["res.users"]
            if all(isinstance(item, int) for item in users):
                return self.env["res.users"].browse(users)
            ids = [
                item.id if isinstance(item, models.BaseModel) else int(item)
                for item in users
            ]
            return self.env["res.users"].browse(ids)
        return users

    def search_or_create_referral_links(self, users=None, channel="direct"):
        users = self._normalize_referral_users(users)
        source, medium = self._referral_utm_records(channel)
        LinkTracker = self.env["link.tracker"].sudo()
        trackers = LinkTracker
        for job in self:
            campaign = job._get_or_create_referral_campaign()
            url = job._referral_link_target_url()
            for user in users:
                reference = f"res.users,{user.id}"
                tracker = LinkTracker.search(
                    [
                        ("url", "=", url),
                        ("campaign_id", "=", campaign.id),
                        ("medium_id", "=", medium.id),
                        ("source_id", "=", source.id),
                        ("utm_reference", "=", reference),
                        ("label", "=", False),
                    ],
                    limit=1,
                )
                if not tracker:
                    tracker = LinkTracker.create(
                        {
                            "url": url,
                            "title": job.name,
                            "campaign_id": campaign.id,
                            "medium_id": medium.id,
                            "source_id": source.id,
                            "utm_reference": reference,
                        }
                    )
                trackers |= tracker
        return trackers

    def get_referral_link(self, channel="direct"):
        self.ensure_one()
        trackers = self.search_or_create_referral_links(
            users=self.env.user, channel=channel
        )
        return trackers[:1].short_url if trackers else ""

    def _referral_click_domain(self, campaign, reference):
        return [
            ("utm_reference", "=", reference),
            ("campaign_id", "=", campaign.id),
        ]

    @api.depends("utm_campaign_id")
    @api.depends_context("uid")
    def _compute_referral_clicks(self):
        reference = f"res.users,{self.env.uid}"
        channels = {
            "direct_clicks": "direct",
            "facebook_clicks": "facebook",
            "twitter_clicks": "twitter",
            "linkedin_clicks": "linkedin",
        }
        source_medium = {}
        for field_name, channel in channels.items():
            source, medium = self._referral_utm_records(channel)
            source_medium[field_name] = (source, medium)
        LinkTracker = self.env["link.tracker"].sudo()
        for job in self:
            values = dict.fromkeys(channels, 0)
            if job.utm_campaign_id:
                source_ids = {pair[0].id for pair in source_medium.values()}
                groups = LinkTracker._read_group(
                    [
                        ("utm_reference", "=", reference),
                        ("campaign_id", "=", job.utm_campaign_id.id),
                        ("source_id", "in", list(source_ids)),
                    ],
                    ["source_id", "medium_id"],
                    ["count:sum"],
                )
                totals = {
                    (source.id, medium.id): total or 0
                    for source, medium, total in groups
                }
                for field_name, (source, medium) in source_medium.items():
                    values[field_name] = totals.get((source.id, medium.id), 0)
            for field_name, value in values.items():
                job[field_name] = value

    def action_share_external(
        self,
    ):
        self.ensure_one()
        channel = self.env.context.get("channel", "direct")
        wizard = self.env["hr.referral.link.to.share"].create(
            {"job_id": self.id, "channel": channel}
        )
        if self.env.context.get("direct_share") or channel != "direct":
            return {
                "type": "ir.actions.act_url",
                "url": wizard.url,
                "target": "new",
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Share Job"),
            "res_model": "hr.referral.link.to.share",
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_referral_campaign(
        self,
    ):
        self.ensure_one()
        default_company_id = self.company_id.id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Promotion Campaign"),
            "res_model": "hr.referral.campaign.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_job_id": self.id,
                "default_company_id": default_company_id,
            },
        }

    def action_send_referral_mail(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send Job by Email"),
            "res_model": "hr.referral.send.mail",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_job_id": self.id,
                "default_url": self.get_referral_link("email"),
            },
        }

    def action_send_referral_sms(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send Job by SMS"),
            "res_model": "hr.referral.send.sms",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_job_id": self.id,
                "default_url": self.get_referral_link("sms"),
            },
        }
