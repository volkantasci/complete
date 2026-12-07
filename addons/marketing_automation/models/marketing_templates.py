# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Clean-room built-in campaign template blueprints."""
from __future__ import annotations

from odoo import api, models
from odoo.exceptions import ValidationError


def _render_clean_email(heading: str, body: str, cta_label: str, cta_url: str) -> str:
    return (
        '<div style="font-family: Inter, Arial, sans-serif; max-width: 600px; '
        'margin: 24px auto; padding: 32px; background: #ffffff; '
        'border: 1px solid #dee2e6; border-radius: 8px; color: #212529;">'
        f'<h2 style="margin: 0 0 12px; color: #714B67; font-weight: 600;">{heading}</h2>'
        f'<p style="margin: 0 0 24px; line-height: 1.6; font-size: 15px;">{body}</p>'
        f'<a href="{cta_url}" style="display: inline-block; padding: 10px 22px; '
        'background: #714B67; color: #ffffff; text-decoration: none; '
        f'border-radius: 4px; font-weight: 500;">{cta_label}</a>'
        "</div>"
    )


class MarketingCampaignTemplates(models.Model):
    _inherit = "marketing.campaign"

    @api.model
    def get_campaign_templates_info(self) -> dict:
        """Return grouped metadata describing built-in starter campaign blueprints."""
        return {
            "hot_contacts": {
                "title": self.env._("Tag Hot Contacts"),
                "description": self.env._(
                    "Greet eligible contacts by email, label engaged clickers as Hot, "
                    "and schedule verification for bounced addresses."
                ),
                "category": "Misc",
                "target": "res.partner",
            },
            "commercial_prospection": {
                "title": self.env._("Commercial prospection"),
                "description": self.env._(
                    "Deliver an introductory catalog and a week-later partnership check-in, "
                    "logging an internal note whenever a contact replies."
                ),
                "category": "Misc",
                "target": "res.partner",
            },
            "welcome": {
                "title": self.env._("Welcome Flow"),
                "description": self.env._(
                    "Send a warm welcome offer to fresh mailing subscribers and "
                    "automatically suppress addresses that bounce."
                ),
                "category": "Marketing",
                "target": "mailing.contact",
            },
            "double_opt_in": {
                "title": self.env._("Double Opt-in"),
                "description": self.env._(
                    "Ask new newsletter subscribers to verify their email address and "
                    "add confirmed contacts to a dedicated list."
                ),
                "category": "Marketing",
                "target": "mailing.contact",
            },
        }

    @api.model
    def get_action_marketing_campaign_from_template(self, template_str: str) -> dict:
        """Instantiate a starter campaign blueprint and return its form window action."""
        builders = {
            "hot_contacts": self._build_template_hot_contacts,
            "commercial_prospection": self._build_template_commercial_prospection,
            "welcome": self._build_template_welcome,
            "double_opt_in": self._build_template_double_opt_in,
        }
        builder = builders.get(template_str)
        if builder is None:
            raise ValidationError(
                self.env._("Unknown campaign template key: %(key)s.", key=template_str)
            )
        campaign = builder()
        campaign.action_sort_steps()
        form_view = self.env.ref("marketing_automation.marketing_campaign_view_form")
        return {
            "type": "ir.actions.act_window",
            "name": campaign.name,
            "res_model": "marketing.campaign",
            "res_id": campaign.id,
            "view_mode": "form",
            "views": [(form_view.id, "form")],
            "target": "current",
        }

    @api.model
    def _create_template_mailing(
        self, campaign, subject: str, heading: str, body: str, cta_label: str, cta_url: str
    ):
        html = _render_clean_email(heading, body, cta_label, cta_url)
        return self.env["mailing.mailing"].create({
            "subject": subject,
            "body_arch": html,
            "body_html": html,
            "campaign_id": campaign.utm_campaign_id.id,
            "mailing_model_id": campaign.model_id.id,
            "mailing_type": "mail",
            "use_in_marketing_automation": True,
            "keep_archives": True,
            "state": "done",
        })

    @api.model
    def _find_field(self, model_name: str, field_name: str):
        return self.env["ir.model.fields"]._get(model_name, field_name)

    @api.model
    def _build_template_hot_contacts(self):
        partner_model = self.env.ref("base.model_res_partner")
        email_field = self._find_field("res.partner", "email_normalized")
        campaign = self.create({
            "title": self.env._("Tag Hot Contacts"),
            "name": self.env._("Tag Hot Contacts"),
            "model_id": partner_model.id,
            "enroll_type": "domain",
            "enroll_domain": repr([
                ("is_blacklisted", "=", False),
                ("email", "!=", False),
                ("user_ids", "=", False),
            ]),
            "enroll_unique_field_id": email_field.id if email_field else False,
        })
        mailing = self._create_template_mailing(
            campaign,
            subject=self.env._("Nice to meet you"),
            heading=self.env._("Welcome to our community"),
            body=self.env._(
                "Thank you for connecting with our team. Browse our latest resources "
                "and discover tools tailored to your daily operations."
            ),
            cta_label=self.env._("Explore Resources"),
            cta_url="https://example.org/resources",
        )
        root_mail = self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Send Welcome Email"),
            "activity_type": "mail",
            "mass_mailing_id": mailing.id,
            "trigger_type": "begin",
            "interval_number": 2,
            "interval_type": "hours",
        })
        hot_tag = self.env["res.partner.category"].search([("name", "=", "Hot")], limit=1)
        if not hot_tag:
            hot_tag = self.env["res.partner.category"].create({"name": "Hot"})
        cat_field = self._find_field("res.partner", "category_id")
        sa_tag = self.env["ir.actions.server"].sudo().create({
            "name": self.env._("Tag Contact as Hot"),
            "model_id": partner_model.id,
            "state": "object_write",
            "update_path": "category_id",
            "update_field_id": cat_field.id if cat_field else False,
            "update_m2m_operation": "add",
            "resource_ref": f"res.partner.category,{hot_tag.id}",
        })
        self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Tag Hot"),
            "activity_type": "action",
            "server_action_id": sa_tag.id,
            "parent_id": root_mail.id,
            "trigger_type": "mail_click",
            "triggering_activity_id": root_mail.id,
            "interval_number": 2,
            "interval_type": "hours",
        })
        todo_type = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        sa_todo = self.env["ir.actions.server"].sudo().create({
            "name": self.env._("Verify bounced email address"),
            "model_id": partner_model.id,
            "state": "next_activity",
            "activity_type_id": todo_type.id if todo_type else False,
            "activity_summary": self.env._("Verify bounced contact email"),
            "activity_user_id": self.env.user.id,
        })
        self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Verify Email Address"),
            "activity_type": "action",
            "server_action_id": sa_todo.id,
            "parent_id": root_mail.id,
            "trigger_type": "mail_bounce",
            "triggering_activity_id": root_mail.id,
            "interval_number": 2,
            "interval_type": "hours",
        })
        return campaign

    @api.model
    def _build_template_commercial_prospection(self):
        partner_model = self.env.ref("base.model_res_partner")
        email_field = self._find_field("res.partner", "email_normalized")
        campaign = self.create({
            "title": self.env._("Commercial prospection"),
            "name": self.env._("Commercial prospection"),
            "model_id": partner_model.id,
            "enroll_type": "domain",
            "enroll_domain": repr([("email", "!=", False)]),
            "enroll_unique_field_id": email_field.id if email_field else False,
        })
        catalog_mail = self._create_template_mailing(
            campaign,
            subject=self.env._("Discover our product catalog"),
            heading=self.env._("Our Latest Catalog Is Ready"),
            body=self.env._(
                "Explore our curated lineup of solutions built to streamline team "
                "productivity and lower operating costs."
            ),
            cta_label=self.env._("View Catalog"),
            cta_url="https://example.org/catalog",
        )
        followup_mail = self._create_template_mailing(
            campaign,
            subject=self.env._("Exploring a potential partnership"),
            heading=self.env._("Let's Start a Conversation"),
            body=self.env._(
                "Following up on our catalog note—reply directly if you would like a "
                "short walkthrough or tailored pricing proposal."
            ),
            cta_label=self.env._("Request Details"),
            cta_url="https://example.org/partnership",
        )
        self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Send Offer Catalog"),
            "activity_type": "mail",
            "mass_mailing_id": catalog_mail.id,
            "trigger_type": "begin",
            "interval_number": 1,
            "interval_type": "hours",
        })
        second_root = self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Partnership Follow-Up"),
            "activity_type": "mail",
            "mass_mailing_id": followup_mail.id,
            "trigger_type": "begin",
            "interval_number": 7,
            "interval_type": "days",
        })
        self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Log Sales Reply Note"),
            "activity_type": "log_note",
            "log_note_body": self.env._(
                "Contact replied to our partnership outreach. Follow up promptly."
            ),
            "parent_id": second_root.id,
            "trigger_type": "mail_reply",
            "triggering_activity_id": second_root.id,
            "interval_number": 1,
            "interval_type": "hours",
        })
        return campaign

    @api.model
    def _build_template_welcome(self):
        mc_model = self.env.ref("mass_mailing.model_mailing_contact")
        email_field = self._find_field("mailing.contact", "email_normalized")
        campaign = self.create({
            "title": self.env._("Welcome Flow"),
            "name": self.env._("Welcome Flow"),
            "model_id": mc_model.id,
            "enroll_type": "domain",
            "enroll_domain": repr([("is_blacklisted", "=", False), ("email", "!=", False)]),
            "enroll_unique_field_id": email_field.id if email_field else False,
        })
        welcome_mail = self._create_template_mailing(
            campaign,
            subject=self.env._("Welcome—enjoy your starter voucher"),
            heading=self.env._("Glad to Have You With Us"),
            body=self.env._(
                "As a new subscriber, you receive early access to release notes and a "
                "special welcome discount on your next order."
            ),
            cta_label=self.env._("Claim Welcome Offer"),
            cta_url="https://example.org/welcome-offer",
        )
        root_mail = self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Send Welcome Discount"),
            "activity_type": "mail",
            "mass_mailing_id": welcome_mail.id,
            "trigger_type": "begin",
            "interval_number": 2,
            "interval_type": "hours",
        })
        sa_bl = self.env["ir.actions.server"].sudo().create({
            "name": self.env._("Blacklist Bounced Address"),
            "model_id": mc_model.id,
            "state": "code",
            "code": (
                "for rec in records:\n"
                "    if rec.email:\n"
                "        env['mail.blacklist'].sudo()._add(rec.email)\n"
            ),
        })
        self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Suppress Bounced Email"),
            "activity_type": "action",
            "server_action_id": sa_bl.id,
            "parent_id": root_mail.id,
            "trigger_type": "mail_bounce",
            "triggering_activity_id": root_mail.id,
            "interval_number": 2,
            "interval_type": "hours",
        })
        return campaign

    @api.model
    def _build_template_double_opt_in(self):
        mc_model = self.env.ref("mass_mailing.model_mailing_contact")
        email_field = self._find_field("mailing.contact", "email_normalized")
        confirmed_list = self.env["mailing.list"].search(
            [("name", "=", "Confirmed contacts")], limit=1
        )
        if not confirmed_list:
            confirmed_list = self.env["mailing.list"].create({"name": "Confirmed contacts"})
        campaign = self.create({
            "title": self.env._("Double Opt-in"),
            "name": self.env._("Double Opt-in"),
            "model_id": mc_model.id,
            "enroll_type": "domain",
            "enroll_domain": repr([("is_blacklisted", "=", False), ("email", "!=", False)]),
            "enroll_unique_field_id": email_field.id if email_field else False,
        })
        confirm_mail = self._create_template_mailing(
            campaign,
            subject=self.env._("Please confirm your subscription"),
            heading=self.env._("Confirm Your Email Address"),
            body=self.env._(
                "Click the button below to verify your email address and finish joining "
                "our newsletter updates list."
            ),
            cta_label=self.env._("Confirm Subscription"),
            cta_url="https://example.org/confirm-subscription",
        )
        root_mail = self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Send Confirmation Email"),
            "activity_type": "mail",
            "mass_mailing_id": confirm_mail.id,
            "trigger_type": "begin",
            "interval_number": 0,
            "interval_type": "hours",
        })
        self.env["marketing.activity"].create({
            "campaign_id": campaign.id,
            "name": self.env._("Add to Confirmed List"),
            "activity_type": "subscribe_to_list",
            "subscribe_to_list_id": confirmed_list.id,
            "subscribe_to_list_action": "add",
            "parent_id": root_mail.id,
            "trigger_type": "mail_click",
            "triggering_activity_id": root_mail.id,
            "interval_number": 0,
            "interval_type": "hours",
        })
        return campaign
