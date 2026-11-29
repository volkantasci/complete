# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteMarketingAutomation(TransactionCase):
    def test_campaign_enrollment_execution_and_opt_out(self):
        p1 = self.env["res.partner"].create(
            {"name": "VIP Prospect Alpha", "email": "alpha@test.io"}
        )
        p2 = self.env["res.partner"].create({"name": "VIP Prospect Beta", "email": "beta@test.io"})
        partner_model = self.env["ir.model"]._get("res.partner")

        campaign = self.env["complete.marketing.campaign"].create(
            {
                "name": "Q2 VIP Nurture",
                "model_id": partner_model.id,
                "audience_domain": f"[('id', 'in', [{p1.id}, {p2.id}])]",
                "step_ids": [
                    Command.create(
                        {
                            "sequence": 10,
                            "name": "Welcome Note",
                            "action_type": "chatter_note",
                            "delay_value": 0,
                            "delay_unit": "hours",
                            "message_subject": "Welcome to Complete",
                            "message_body": "Enrolled in VIP nurture sequence.",
                        }
                    ),
                    Command.create(
                        {
                            "sequence": 20,
                            "name": "3-Day Follow-up Activity",
                            "action_type": "schedule_activity",
                            "delay_value": 3,
                            "delay_unit": "days",
                            "message_subject": "Call VIP Prospect",
                            "message_body": "Schedule live demo call.",
                        }
                    ),
                ],
            }
        )
        campaign.action_start()
        self.assertEqual(campaign.state, "running")
        self.assertEqual(campaign.enrolled_count, 2)

        # Opt out partner 2 before execution
        part_p2 = campaign.participant_ids.filtered(lambda p: p.res_id == p2.id)
        part_p2.action_opt_out()
        self.assertEqual(part_p2.state, "unsubscribed")

        # Execute immediate step (delay=0) -> only p1 executes step 1
        ran_now = campaign.action_execute_due_steps()
        self.assertEqual(ran_now, 1)
        self.assertEqual(campaign.completed_count, 0)

        # Advance 4 days -> executes step 2 (schedule activity) and completes p1
        ran_later = campaign.action_execute_due_steps(
            reference_dt=fields.Datetime.now() + timedelta(days=4)
        )
        self.assertEqual(ran_later, 1)
        self.assertEqual(campaign.completed_count, 1)
        self.assertTrue(
            p1.activity_ids.filtered(lambda a: a.summary == "Call VIP Prospect")
        )
