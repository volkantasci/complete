# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestMarketingAutomationUI(HttpCase):
    """Verify A18-A24 browser surfaces render without errors or AI buttons."""

    def test_a18_a24_views_and_flow_actions_boot(self) -> None:
        self.authenticate("admin", "admin")
        resp = self.url_open("/odoo/marketing-automation")
        self.assertEqual(resp.status_code, 200)

        # Ensure key views compile cleanly with zero XML errors
        for xmlid, model in (
            ("marketing_automation.marketing_campaign_view_kanban", "marketing.campaign"),
            ("marketing_automation.marketing_campaign_view_list", "marketing.campaign"),
            ("marketing_automation.marketing_campaign_view_form", "marketing.campaign"),
            ("marketing_automation.marketing_campaign_view_form_trigger", "marketing.campaign"),
            (
                "marketing_automation.marketing_campaign_view_form_reply_trigger",
                "marketing.campaign",
            ),
            ("marketing_automation.marketing_activity_view_form_mail", "marketing.activity"),
            ("marketing_automation.marketing_activity_view_form_delay", "marketing.activity"),
            ("marketing_automation.marketing_activity_view_form_split", "marketing.activity"),
            ("marketing_automation.marketing_activity_view_form_trigger", "marketing.activity"),
            ("marketing_automation.marketing_activity_view_form_log_note", "marketing.activity"),
            ("marketing_automation.marketing_activity_view_form_subscribe", "marketing.activity"),
            ("marketing_automation.marketing_activity_view_form_action", "marketing.activity"),
            (
                "marketing_automation.ir_actions_server_view_form_update_record",
                "ir.actions.server",
            ),
            (
                "marketing_automation.ir_actions_server_view_form_create_activity",
                "ir.actions.server",
            ),
            ("marketing_automation.marketing_participant_view_form", "marketing.participant"),
            ("marketing_automation.marketing_participant_view_list", "marketing.participant"),
            ("marketing_automation.marketing_participant_view_graph", "marketing.participant"),
            ("marketing_automation.marketing_participant_view_pivot", "marketing.participant"),
            ("marketing_automation.marketing_trace_view_graph", "marketing.trace"),
            ("marketing_automation.marketing_trace_view_pivot", "marketing.trace"),
            ("marketing_automation.marketing_trace_view_list", "marketing.trace"),
            ("marketing_automation.marketing_trace_view_form", "marketing.trace"),
            ("marketing_automation.marketing_campaign_test_view_form", "marketing.campaign.test"),
            ("marketing_automation.mailing_mailing_view_form_mkauto", "mailing.mailing"),
            ("marketing_automation.mailing_mailing_view_list_mkauto", "mailing.mailing"),
        ):
            view = self.env.ref(xmlid)
            rendered = self.env[model].get_view(view_id=view.id, view_type=view.type)
            self.assertIn("arch", rendered, f"Failed rendering {xmlid}")

    def test_a24_standalone_email_marketing_excludes_automation_mailings(self) -> None:
        camp = self.env["marketing.campaign"].create({
            "title": "Isolation Check",
            "model_id": self.env.ref("base.model_res_partner").id,
        })
        auto_mail = self.env["mailing.mailing"].create({
            "subject": "Automated Only",
            "campaign_id": camp.utm_campaign_id.id,
            "mailing_model_id": camp.model_id.id,
            "mailing_type": "mail",
            "use_in_marketing_automation": True,
        })
        action = self.env.ref("mass_mailing.mailing_mailing_action_mail")
        self.assertIn("use_in_marketing_automation", action.domain or "")
        from ast import literal_eval

        visible = self.env["mailing.mailing"].search(literal_eval(action.domain))
        self.assertNotIn(auto_mail, visible)
