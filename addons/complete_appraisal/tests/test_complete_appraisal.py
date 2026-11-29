# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestCompleteAppraisal(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = cls.env["hr.employee"].create({"name": "Defne Kaya"})
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Emre Demir", "parent_id": cls.manager.id}
        )

    def test_appraisal_goal_weighting_completion_and_ai_synthesis(self):
        review = self.env["complete.appraisal.review"].create(
            {
                "employee_id": self.employee.id,
                "review_period": "2026 H1",
                "employee_self_notes": "<p>Delivered MRP Gantt and reduced downtime.</p>",
                "manager_notes": (
                    "<p>Strong technical ownership; mentor junior devs next cycle.</p>"
                ),
                "goal_ids": [
                    Command.create(
                        {
                            "title": "Launch MRP Gantt",
                            "weight_pct": 60.0,
                            "progress_pct": 100.0,
                            "goal_state": "achieved",
                        }
                    ),
                    Command.create(
                        {
                            "title": "Zero Critical Bugs",
                            "weight_pct": 40.0,
                            "progress_pct": 50.0,
                            "goal_state": "open",
                        }
                    ),
                ],
            }
        )
        self.assertEqual(review.manager_id, self.manager)
        self.assertAlmostEqual(review.weighted_goal_score, 80.0, places=2)

        review.action_launch()
        self.assertEqual(review.review_state, "in_progress")

        # Cannot complete without rating
        with self.assertRaises(UserError):
            review.action_complete()

        fake_ai = {
            "content": json.dumps(
                {
                    "summary": "Delivered key MRP milestone with 80% weighted goal completion.",
                    "growth_actions": "Lead weekly code reviews and mentor two junior engineers.",
                }
            )
        }
        with patch.object(
            type(self.env["complete.ai.gateway"]),
            "olg_chat",
            return_value=fake_ai,
        ):
            review.action_ai_synthesize()

        self.assertIn("MRP milestone", review.ai_synthesis)
        self.assertIn("mentor", review.ai_growth_actions)
        self.assertTrue(review.ai_last_generated_at)

        review.rating_id = self.env.ref("complete_appraisal.appraisal_scale_4")
        review.action_complete()
        self.assertEqual(review.review_state, "completed")
        self.assertTrue(review.completed_date)

    def test_goal_percentage_constraint(self):
        review = self.env["complete.appraisal.review"].create(
            {"employee_id": self.employee.id, "review_period": "2026 H2"}
        )
        with self.assertRaises(ValidationError):
            self.env["complete.appraisal.goal"].create(
                {"review_id": review.id, "title": "Invalid goal", "progress_pct": 120.0}
            )
