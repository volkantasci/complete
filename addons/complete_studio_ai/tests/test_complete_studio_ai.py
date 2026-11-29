# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteStudioAi(TransactionCase):
    def test_ai_design_and_publish_live_app(self):
        gw_cls = type(self.env["complete.ai.gateway"])
        app = self.env["complete.studio.app"].create(
            {
                "name": "Warranty Claims",
                "technical_slug": "warranty_claim",
                "ai_prompt": "Track customer warranty claims with serial number and severity.",
            }
        )
        mock_blueprint = {
            "content": json.dumps(
                {
                    "use_chatter": True,
                    "fields": [
                        {
                            "label": "Serial Number",
                            "slug": "serial_no",
                            "ttype": "char",
                            "required": True,
                            "show_in_list": True,
                        },
                        {
                            "label": "Severity",
                            "slug": "severity",
                            "ttype": "selection",
                            "selection_options": "low:Low, high:High",
                            "show_in_list": True,
                        },
                        {
                            "label": "Customer",
                            "slug": "customer_id",
                            "ttype": "many2one",
                            "relation_model": "res.partner",
                            "show_in_list": True,
                        },
                    ],
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=mock_blueprint):
            app.action_ai_design_app()

        self.assertEqual(len(app.field_ids), 3)
        app.action_publish()
        self.assertIn("x_warranty_claim", self.env)
        rec = self.env["x_warranty_claim"].create(
            {"x_name": "CLM-1", "x_serial_no": "SN-999", "x_severity": "high"}
        )
        self.assertEqual(rec.x_severity, "high")
        app.action_unpublish()

    def test_ai_extension_and_automation_drafter(self):
        gw_cls = type(self.env["complete.ai.gateway"])
        partner_model = self.env["ir.model"]._get("res.partner")

        ext = self.env["complete.studio.extension"].create(
            {
                "name": "KYC Fields",
                "model_id": partner_model.id,
                "ai_prompt": "Add KYC verified checkbox and risk tier selection.",
            }
        )
        mock_ext = {
            "content": json.dumps(
                {
                    "section_title": "KYC Compliance",
                    "fields": [
                        {"label": "KYC Verified", "slug": "kyc_ok", "ttype": "boolean"},
                        {
                            "label": "Risk Tier",
                            "slug": "risk_tier",
                            "ttype": "selection",
                            "selection_options": "low:Low, med:Medium, high:High",
                        },
                    ],
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=mock_ext):
            ext.action_ai_suggest_fields()
        self.assertEqual(ext.section_title, "KYC Compliance")
        self.assertEqual(len(ext.field_ids), 2)

        auto = self.env["complete.studio.automation"].create(
            {
                "name": "KYC Welcome Activity",
                "model_id": partner_model.id,
                "ai_prompt": "Schedule a compliance check activity when a new partner is created.",
            }
        )
        mock_auto = {
            "content": json.dumps(
                {
                    "trigger": "on_create",
                    "filter_domain": "[]",
                    "action_kind": "schedule_activity",
                    "note_summary": "Run KYC Check",
                    "note_body": "Verify customer identity documents.",
                }
            )
        }
        with patch.object(gw_cls, "olg_chat", return_value=mock_auto):
            auto.action_ai_draft_automation()
        self.assertEqual(auto.trigger, "on_create")
        self.assertEqual(auto.action_kind, "schedule_activity")
        self.assertEqual(auto.note_summary, "Run KYC Check")
