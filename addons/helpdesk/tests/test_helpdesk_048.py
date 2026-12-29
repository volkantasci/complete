# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskFlowDelta048(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team_a = cls.env["helpdesk.team"].create({"name": "R6 Team A", "use_sla": True})
        cls.team_b = cls.env["helpdesk.team"].create({"name": "R6 Team B", "use_sla": True})
        cls.stage_new = cls.env["helpdesk.stage"].create({
            "name": "R6 New", "sequence": 1, "team_ids": [Command.set([cls.team_a.id])]
        })
        cls.stage_wip = cls.env["helpdesk.stage"].create({
            "name": "R6 In Progress", "sequence": 2,
            "team_ids": [Command.set([cls.team_a.id])],
        })
        cls.stage_late = cls.env["helpdesk.stage"].create({
            "name": "R6 Later", "sequence": 3, "team_ids": [Command.set([cls.team_a.id])]
        })
        cls.stage_solved = cls.env["helpdesk.stage"].create({
            "name": "R6 Solved", "sequence": 4, "fold": True,
            "team_ids": [Command.set([cls.team_a.id])],
        })
        cls.team_a.stage_ids = [
            Command.set(
                [cls.stage_new.id, cls.stage_wip.id, cls.stage_late.id, cls.stage_solved.id]
            )
        ]
        cls.stage_b = cls.env["helpdesk.stage"].create({
            "name": "R6 B New", "sequence": 1, "team_ids": [Command.set([cls.team_b.id])]
        })
        cls.stage_b_late = cls.env["helpdesk.stage"].create({
            "name": "R6 B Later", "sequence": 3, "team_ids": [Command.set([cls.team_b.id])]
        })
        cls.team_b.stage_ids = [Command.set([cls.stage_b.id, cls.stage_b_late.id])]

    def test_r6_stage_team_removal_cleans_team_policy_exclusions(self):
        shared = self.env["helpdesk.stage"].create({
            "name": "R6 Shared Hold", "sequence": 9,
            "team_ids": [Command.set([self.team_a.id, self.team_b.id])],
        })
        other_hold = self.env["helpdesk.stage"].create({
            "name": "R6 Other Hold", "sequence": 10,
            "team_ids": [Command.set([self.team_a.id])],
        })
        policy_a = self.env["helpdesk.sla"].create({
            "name": "R6 Policy A",
            "team_id": self.team_a.id,
            "stage_id": self.stage_solved.id,
            "time": 8.0,
            "exclude_stage_ids": [Command.set([shared.id, other_hold.id])],
        })
        policy_b = self.env["helpdesk.sla"].create({
            "name": "R6 Policy B Archived",
            "team_id": self.team_b.id,
            "active": False,
            "stage_id": self.stage_b_late.id,
            "time": 4.0,
            "exclude_stage_ids": [Command.set([shared.id])],
        })
        # Removing team A from the shared stage cleans only team A's policy.
        shared.write({"team_ids": [Command.set([self.team_b.id])]})
        self.assertNotIn(shared, policy_a.exclude_stage_ids)
        self.assertIn(other_hold, policy_a.exclude_stage_ids)
        self.assertIn(shared, policy_b.with_context(active_test=False).exclude_stage_ids)

    def test_r6_archiving_stage_keeps_ticket_cascade_and_cleanup(self):
        stage = self.env["helpdesk.stage"].create({
            "name": "R6 Archive Me", "sequence": 11,
            "team_ids": [Command.set([self.team_a.id, self.team_b.id])],
        })
        policy_a = self.env["helpdesk.sla"].create({
            "name": "R6 Archive Policy A",
            "team_id": self.team_a.id,
            "stage_id": self.stage_solved.id,
            "time": 8.0,
            "exclude_stage_ids": [Command.set([stage.id])],
        })
        ticket = self.env["helpdesk.ticket"].create({
            "name": "R6 archive ticket", "team_id": self.team_a.id, "stage_id": stage.id,
        })
        # One write removes the team and archives the stage: both cascade and
        # exclusion cleanup run for that write.
        stage.write({"active": False, "team_ids": [Command.set([self.team_b.id])]})
        ticket.invalidate_recordset(["active"])
        self.assertFalse(ticket.active)
        self.assertNotIn(stage, policy_a.exclude_stage_ids)

    def test_r7_sla_reach_after_target_leaves_team(self):
        policy = self.env["helpdesk.sla"].create({
            "name": "R7 Reach",
            "team_id": self.team_a.id,
            "stage_id": self.stage_wip.id,
            "time": 8.0,
        })
        ticket = self.env["helpdesk.ticket"].create({
            "name": "R7 ticket", "team_id": self.team_a.id, "stage_id": self.stage_new.id,
        })
        status = ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy)
        self.assertTrue(status)
        self.assertFalse(status.reached_datetime)
        # Reaching the target stage marks it reached.
        ticket.write({"stage_id": self.stage_wip.id})
        status.invalidate_recordset(["reached_datetime"])
        self.assertTrue(status.reached_datetime)
        # The target stage leaves the team; a later stage keeps it reached.
        self.stage_wip.write({"team_ids": [Command.set([self.team_b.id])]})
        ticket.write({"stage_id": self.stage_late.id})
        status.invalidate_recordset(["reached_datetime"])
        self.assertTrue(status.reached_datetime)

    def test_r7_skipped_target_keeps_status_and_marks_reached(self):
        policy = self.env["helpdesk.sla"].create({
            "name": "R7 Skip",
            "team_id": self.team_a.id,
            "stage_id": self.stage_wip.id,
            "time": 8.0,
        })
        ticket = self.env["helpdesk.ticket"].create({
            "name": "R7 skipped", "team_id": self.team_a.id, "stage_id": self.stage_new.id,
        })
        status = ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy)
        self.assertTrue(status)
        ticket.write({"stage_id": self.stage_late.id})
        self.assertTrue(ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy))
        status.invalidate_recordset(["reached_datetime"])
        self.assertTrue(status.reached_datetime)

    def test_r7_team_transfer_keeps_previous_team_reached(self):
        policy_a = self.env["helpdesk.sla"].create({
            "name": "R7 Team A policy",
            "team_id": self.team_a.id,
            "stage_id": self.stage_wip.id,
            "time": 8.0,
        })
        policy_b = self.env["helpdesk.sla"].create({
            "name": "R7 Team B policy",
            "team_id": self.team_b.id,
            "stage_id": self.stage_b_late.id,
            "time": 8.0,
        })
        ticket = self.env["helpdesk.ticket"].create({
            "name": "R7 transfer", "team_id": self.team_a.id, "stage_id": self.stage_wip.id,
        })
        status_a = ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy_a)
        self.assertTrue(status_a.reached_datetime)
        reached_before = status_a.reached_datetime
        ticket.write({"team_id": self.team_b.id})
        status_a.invalidate_recordset(["reached_datetime"])
        self.assertEqual(status_a.reached_datetime, reached_before)
        # Team B's policy now applies.
        self.assertTrue(ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy_b))
        # Later stage moves on team B do not clear team A's reached status.
        ticket.write({"stage_id": self.stage_b_late.id})
        status_a.invalidate_recordset(["reached_datetime"])
        self.assertEqual(status_a.reached_datetime, reached_before)

    def test_r7_skipped_target_after_deadline_is_reached_late(self):
        policy = self.env["helpdesk.sla"].create({
            "name": "R7 One hour policy",
            "team_id": self.team_a.id,
            "stage_id": self.stage_wip.id,
            "time": 1.0,
        })
        ticket = self.env["helpdesk.ticket"].create({
            "name": "R7 late skip", "team_id": self.team_a.id, "stage_id": self.stage_new.id,
        })
        status = ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy)
        self.assertTrue(status)
        deadline = status.deadline
        self.assertTrue(deadline)
        # Jump past the deadline, then skip directly past the target stage.
        late = deadline + timedelta(hours=2)
        with patch.object(fields.Datetime, "now", return_value=late):
            ticket.write({"stage_id": self.stage_solved.id})
        ticket.invalidate_recordset()
        status.invalidate_recordset()
        self.assertTrue(status.reached_datetime)
        self.assertEqual(status.status, "failed")
        self.assertTrue(ticket.sla_reached_late)

    def test_r7_apply_keeping_reached_keeps_passed_target(self):
        policy_a = self.env["helpdesk.sla"].create({
            "name": "R7 Apply A",
            "team_id": self.team_a.id,
            "stage_id": self.stage_wip.id,
            "time": 8.0,
        })
        policy_b = self.env["helpdesk.sla"].create({
            "name": "R7 Apply B",
            "team_id": self.team_b.id,
            "stage_id": self.stage_b_late.id,
            "time": 8.0,
        })
        ticket = self.env["helpdesk.ticket"].create({
            "name": "R7 apply keep", "team_id": self.team_a.id, "stage_id": self.stage_new.id,
        })
        status_a = ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy_a)
        self.assertTrue(status_a)
        # Move past the target and re-apply SLAs keeping reached statuses.
        ticket.write({"stage_id": self.stage_solved.id})
        self.assertTrue(ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy_a))
        status_a.invalidate_recordset(["reached_datetime"])
        self.assertTrue(status_a.reached_datetime)
        self.assertFalse(ticket.sla_status_ids.filtered(lambda s: s.sla_id == policy_b))

    def test_r8_inbound_email_description_keeps_forwarded_content(self):
        team = self.env["helpdesk.team"].create({"name": "R8 Email Desk"})
        ticket = (
            self.env["helpdesk.ticket"]
            .with_context(default_team_id=team.id)
            .message_new(
                {
                    "subject": "Fwd: Delivery question",
                    "email_from": "Customer <r8.customer@example.com>",
                    "body": (
                        "<p>Forwarded message header</p>"
                        "<blockquote>Original quoted content</blockquote>"
                        "<p>--<br/>Best regards, Customer</p>"
                    ),
                }
            )
        )
        self.assertEqual(ticket.partner_email, "r8.customer@example.com")
        self.assertIn("Forwarded message header", ticket.description or "")
        self.assertIn("Original quoted content", ticket.description or "")
        self.assertIn("Best regards, Customer", ticket.description or "")

    def test_r8_description_existing_value_preserved(self):
        team = self.env["helpdesk.team"].create({"name": "R8 Existing Desk"})
        ticket = (
            self.env["helpdesk.ticket"]
            .with_context(default_team_id=team.id)
            .message_new(
                {
                    "subject": "Existing description",
                    "email_from": "r8.existing@example.com",
                    "body": "<p>Body should not override.</p>",
                },
                {"description": "<p>Custom description</p>"},
            )
        )
        self.assertIn("Custom description", ticket.description or "")
        self.assertNotIn("Body should not override", ticket.description or "")

    def test_r8_description_empty_body_left_empty(self):
        team = self.env["helpdesk.team"].create({"name": "R8 Empty Desk"})
        ticket = (
            self.env["helpdesk.ticket"]
            .with_context(default_team_id=team.id)
            .message_new(
                {
                    "subject": "No body",
                    "email_from": "r8.empty@example.com",
                    "body": "",
                }
            )
        )
        self.assertFalse(ticket.description)
