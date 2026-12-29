# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskFlow(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.helpdesk_user_group = cls.env.ref("helpdesk.group_helpdesk_user")
        cls.helpdesk_manager_group = cls.env.ref("helpdesk.group_helpdesk_manager")

        cls.agent_a = cls.env["res.users"].create(
            {
                "name": "Agent Alpha",
                "login": "agent_alpha_hd_test",
                "email": "alpha@example.com",
                "group_ids": [
                    Command.set([cls.env.ref("base.group_user").id, cls.helpdesk_user_group.id])
                ],
            }
        )
        cls.agent_b = cls.env["res.users"].create(
            {
                "name": "Agent Beta",
                "login": "agent_beta_hd_test",
                "email": "beta@example.com",
                "group_ids": [
                    Command.set([cls.env.ref("base.group_user").id, cls.helpdesk_user_group.id])
                ],
            }
        )
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Acorn Manufacturing",
                "email": "support@acorn.example.com",
                "phone": "+1 555 0100",
            }
        )
        cls.team = cls.env["helpdesk.team"].create(
            {
                "name": "QA Support Team",
                "use_sla": True,
                "privacy_visibility": "portal",
                "member_ids": [Command.set([cls.agent_a.id, cls.agent_b.id])],
            }
        )
        cls.stage_new = cls.env["helpdesk.stage"].create(
            {
                "name": "QA New",
                "sequence": 1,
                "fold": False,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.stage_wip = cls.env["helpdesk.stage"].create(
            {
                "name": "QA In Progress",
                "sequence": 2,
                "fold": False,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.stage_hold = cls.env["helpdesk.stage"].create(
            {
                "name": "QA On Hold",
                "sequence": 3,
                "fold": False,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.stage_done = cls.env["helpdesk.stage"].create(
            {
                "name": "QA Solved",
                "sequence": 4,
                "fold": True,
                "team_ids": [Command.set([cls.team.id])],
            }
        )
        cls.team.stage_ids = [
            Command.set([cls.stage_new.id, cls.stage_wip.id, cls.stage_hold.id, cls.stage_done.id])
        ]

    def test_ticket_lifecycle_sequence_display_and_sorting(self):
        t1 = self.env["helpdesk.ticket"].create(
            {
                "name": "Motor vibration check",
                "team_id": self.team.id,
                "partner_id": self.customer.id,
            }
        )
        t2 = self.env["helpdesk.ticket"].create(
            {
                "name": "Belt tension noise",
                "team_id": self.team.id,
                "partner_id": self.customer.id,
            }
        )
        self.assertTrue(t1.ticket_ref)
        self.assertEqual(len(t1.ticket_ref), 5)
        self.assertIn(f"(#{t1.ticket_ref})", t1.display_name)
        self.assertIn(self.customer.name, t1.with_context(with_partner=True).display_name)

        ordered = self.env["helpdesk.ticket"].search(
            [("id", "in", [t1.id, t2.id])], order="ticket_ref asc"
        )
        self.assertEqual(ordered.ids, [t1.id, t2.id])

        # Stage close and reopen lifecycle
        t1.write({"stage_id": self.stage_done.id, "closed_by_partner": True})
        self.assertTrue(t1.close_date)
        t1.write({"stage_id": self.stage_wip.id})
        self.assertFalse(t1.close_date)
        self.assertFalse(t1.closed_by_partner)

    def test_auto_assignment_strategies(self):
        # 1. Round-robin ('randomly')
        self.team.write(
            {
                "auto_assignment": True,
                "assign_method": "randomly",
                "member_ids": [Command.set([self.agent_a.id, self.agent_b.id])],
            }
        )
        t1 = self.env["helpdesk.ticket"].create({"name": "RR 1", "team_id": self.team.id})
        t2 = self.env["helpdesk.ticket"].create({"name": "RR 2", "team_id": self.team.id})
        self.assertTrue(t1.user_id)
        self.assertTrue(t2.user_id)
        self.assertNotEqual(t1.user_id, t2.user_id)

        # 2. Balanced workload
        self.team.write({"assign_method": "balanced"})
        self.env["helpdesk.ticket"].create(
            {"name": "Extra load A", "team_id": self.team.id, "user_id": self.agent_a.id}
        )
        t_bal = self.env["helpdesk.ticket"].create({"name": "Balanced", "team_id": self.team.id})
        self.assertEqual(t_bal.user_id, self.agent_b)

        # 3. Tag-based dispatch (including adding tags to unassigned ticket)
        tag_net = self.env["helpdesk.tag"].create({"name": "QA-Net-Special"})
        self.env["helpdesk.tag.assignment"].create(
            {
                "team_id": self.team.id,
                "tag_id": tag_net.id,
                "user_ids": [Command.set([self.agent_b.id])],
            }
        )
        self.team.write({"assign_method": "tags"})
        t_unassigned = self.env["helpdesk.ticket"].create(
            {"name": "Tag dispatch later", "team_id": self.team.id}
        )
        self.assertFalse(t_unassigned.user_id)
        t_unassigned.write({"tag_ids": [Command.link(tag_net.id)]})
        self.assertEqual(t_unassigned.user_id, self.agent_b)

    def test_sla_engine_criteria_pause_and_reach(self):
        sla = self.env["helpdesk.sla"].create(
            {
                "name": "QA 8h Urgent SLA",
                "team_id": self.team.id,
                "stage_id": self.stage_done.id,
                "time": 8.0,
                "criteria_domain": "[('priority', '=', '3')]",
                "exclude_stage_ids": [Command.set([self.stage_hold.id])],
            }
        )
        low_ticket = self.env["helpdesk.ticket"].create(
            {"name": "Low prio", "team_id": self.team.id, "priority": "0"}
        )
        self.assertNotIn(sla, low_ticket.sla_ids)

        urgent_ticket = self.env["helpdesk.ticket"].create(
            {"name": "Urgent outage", "team_id": self.team.id, "priority": "3"}
        )
        self.assertIn(sla, urgent_ticket.sla_ids)
        status = urgent_ticket.sla_status_ids.filtered(lambda s: s.sla_id == sla)
        self.assertEqual(status.status, "ongoing")
        self.assertTrue(status.deadline)

        # Moving to excluded stage freezes deadline
        urgent_ticket.write({"stage_id": self.stage_hold.id})
        self.assertFalse(status.deadline)

        # Resuming recomputes deadline and closing reaches SLA
        urgent_ticket.write({"stage_id": self.stage_wip.id})
        self.assertTrue(status.deadline)
        urgent_ticket.write({"stage_id": self.stage_done.id})
        self.assertTrue(status.reached_datetime)
        self.assertEqual(status.status, "reached")
        self.assertTrue(urgent_ticket.sla_success)

        # Moving back un-reaches SLA
        urgent_ticket.write({"stage_id": self.stage_wip.id})
        self.assertFalse(status.reached_datetime)

    def test_inbound_email_and_response_metrics(self):
        ticket = (
            self.env["helpdesk.ticket"]
            .with_context(default_team_id=self.team.id)
            .message_new(
                {
                    "subject": "Email inquiry about pump",
                    "email_from": "Alice Customer <alice.pump@example.com>",
                    "body": "<p>Pump pressure dropped.</p><p>--<br/>Best, Alice</p>",
                }
            )
        )
        self.assertEqual(ticket.name, "Email inquiry about pump")
        self.assertEqual(ticket.partner_email, "alice.pump@example.com")
        self.assertIn("Pump pressure dropped.", ticket.description or "")
        # R8: the sanitized incoming body is kept as is, signature included.
        self.assertIn("Best, Alice", ticket.description or "")
        self.assertTrue(ticket.unanswered)

        # Agent posts public reply -> updates response metrics and clears unanswered
        ticket.with_user(self.agent_a).message_post(
            body="We are inspecting the pump logs now.",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
        self.assertFalse(ticket.unanswered)
        self.assertEqual(ticket.answered_customer_message_count, 1)

    def test_stage_delete_wizard_and_auto_close(self):
        empty_stage = self.env["helpdesk.stage"].create(
            {"name": "Temporary Stage", "team_ids": [Command.set([self.team.id])]}
        )
        wiz = self.env["helpdesk.stage.delete.wizard"].create(
            {"stage_ids": [Command.set([empty_stage.id])]}
        )
        self.assertEqual(wiz.ticket_count, 0)
        wiz.action_unlink()
        self.assertFalse(empty_stage.exists())

        # Populated stage archives instead of deleting
        t_hold = self.env["helpdesk.ticket"].create(
            {"name": "Hold ticket", "team_id": self.team.id, "stage_id": self.stage_hold.id}
        )
        wiz2 = self.env["helpdesk.stage.delete.wizard"].create(
            {"stage_ids": [Command.set([self.stage_hold.id])]}
        )
        self.assertGreaterEqual(wiz2.ticket_count, 1)
        wiz2.action_archive()
        self.assertFalse(self.stage_hold.active)
        self.assertFalse(t_hold.active)

        # Unarchive restores stage and returns wizard to restore tickets
        res = self.stage_hold.action_unarchive()
        self.assertIsInstance(res, dict)
        unarchive_wiz = self.env["helpdesk.stage.delete.wizard"].browse(res["res_id"])
        unarchive_wiz.action_unarchive_ticket()
        self.assertTrue(t_hold.active)

        # Auto-close cron closes inactive tickets
        self.team.write(
            {
                "auto_close_ticket": True,
                "auto_close_day": 5,
                "to_stage_id": self.stage_done.id,
                "auto_close_ticket_reminder": False,
            }
        )
        old_ticket = self.env["helpdesk.ticket"].create(
            {"name": "Stale ticket", "team_id": self.team.id, "stage_id": self.stage_wip.id}
        )
        self.env.flush_all()
        old_dt = fields.Datetime.now() - timedelta(days=10)
        self.env.cr.execute(
            "UPDATE helpdesk_ticket SET write_date = %s, date_last_stage_update = %s WHERE id = %s",
            (old_dt, old_dt, old_ticket.id),
        )
        old_ticket.invalidate_recordset()
        self.env["helpdesk.team"]._cron_auto_close_tickets()
        old_ticket.invalidate_recordset()
        self.assertEqual(old_ticket.stage_id, self.stage_done)

    def test_reporting_sql_views_and_partner_guard(self):
        ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Report test ticket",
                "team_id": self.team.id,
                "partner_id": self.customer.id,
                "priority": "3",
            }
        )
        self.env.flush_all()
        report_row = self.env["helpdesk.ticket.report.analysis"].search(
            [("ticket_id", "=", ticket.id)]
        )
        self.assertEqual(len(report_row), 1)
        self.assertEqual(report_row.team_id, self.team)

        # Partner ticket count & cross-company guard
        self.customer.invalidate_recordset(["ticket_count"])
        self.assertGreaterEqual(self.customer.ticket_count, 1)
        other_company = self.env["res.company"].create({"name": "Other Co HD"})
        with self.assertRaises(ValidationError):
            self.customer.write({"company_id": other_company.id})
