# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLivechatHelpdeskBridge(TransactionCase):
    def test_slash_commands_pagination_and_chatbot_metrics(self):
        team = self.env["helpdesk.team"].create(
            {
                "name": "Realtime Desk",
                "use_website_helpdesk_livechat": True,
            }
        )
        lc_chan = self.env["im_livechat.channel"].search([("name", "=", team.name)], limit=1)
        visitor = self.env["res.partner"].create(
            {"name": "Samira Patel", "email": "samira.patel@example.test"}
        )
        room = self.env["discuss.channel"].create(
            {
                "name": "Samira Live Session",
                "channel_type": "livechat",
                "livechat_channel_id": lc_chan.id,
                "channel_member_ids": [
                    (0, 0, {"partner_id": self.env.user.partner_id.id}),
                    (0, 0, {"partner_id": visitor.id}),
                ],
            }
        )
        room.message_post(body="Need status on parcel 902.", author_id=visitor.id)

        # Empty /ticket hint returns cleanly without creating a ticket
        before_count = self.env["helpdesk.ticket"].search_count(
            [("origin_channel_id", "=", room.id)]
        )
        room.execute_command_helpdesk(body="/ticket")
        self.assertEqual(
            self.env["helpdesk.ticket"].search_count([("origin_channel_id", "=", room.id)]),
            before_count,
        )

        # Non-empty /ticket logs ticket linked to origin channel
        room.execute_command_helpdesk(body="/ticket Parcel delay check")
        created = self.env["helpdesk.ticket"].search([("origin_channel_id", "=", room.id)])
        self.assertEqual(len(created), 1)
        self.assertIn("parcel 902", created.description or "")
        self.assertTrue(room.has_helpdesk_ticket)

        # Pagination via fetch_ticket_by_keyword (7 matching -> 5 + 2)
        for idx in range(7):
            self.env["helpdesk.ticket"].create({"name": f"BatchTokenZ {idx}", "team_id": team.id})
        page_one = self.env["discuss.channel"].fetch_ticket_by_keyword("BatchTokenZ", 0, 5)
        self.assertEqual(len(page_one["tickets"]), 5)
        self.assertTrue(page_one["has_more"])
        page_two = self.env["discuss.channel"].fetch_ticket_by_keyword("BatchTokenZ", 5, 5)
        self.assertEqual(len(page_two["tickets"]), 2)
        self.assertFalse(page_two["has_more"])

        # Chatbot script execution + ticket counter
        script = self.env["chatbot.script"].create({"title": "Desk Intake Bot"})
        self.env["chatbot.script.step"].create(
            {
                "chatbot_script_id": script.id,
                "step_type": "question_email",
                "message": "Share your email address.",
                "sequence": 10,
            }
        )
        step_ticket = self.env["chatbot.script.step"].create(
            {
                "chatbot_script_id": script.id,
                "step_type": "create_ticket",
                "message": "Ticket recorded.",
                "helpdesk_team_id": team.id,
                "sequence": 20,
            }
        )
        outcome = step_ticket._process_step(room)
        self.assertTrue(outcome["ticket"])
        script.invalidate_recordset(["ticket_count"])
        self.assertEqual(script.ticket_count, 1)

    def test_chatbot_email_before_ticket_paths_and_channel_guard(self):
        """R34 path check and R35 create-values channel guard."""
        team = self.env["helpdesk.team"].create(
            {"name": "Guard Desk", "use_website_helpdesk_livechat": True}
        )
        Script = self.env["chatbot.script"]
        Step = self.env["chatbot.script.step"]
        Answer = self.env["chatbot.script.answer"]

        # No ticket step always passes.
        no_ticket = Script.create({"title": "No Ticket Script"})
        Step.create({"chatbot_script_id": no_ticket.id, "step_type": "text", "message": "Hi"})

        # Linear email -> ticket passes.
        linear = Script.create({"title": "Linear Email Ticket"})
        Step.create(
            {"chatbot_script_id": linear.id, "step_type": "question_email", "sequence": 10}
        )
        Step.create(
            {
                "chatbot_script_id": linear.id,
                "step_type": "create_ticket",
                "helpdesk_team_id": team.id,
                "sequence": 20,
            }
        )

        # Selection branch skipping the email step is rejected on save.
        branching = Script.create({"title": "Branching Bad"})
        q = Step.create(
            {"chatbot_script_id": branching.id, "step_type": "question_selection", "sequence": 10}
        )
        ans_email = Answer.create({"script_step_id": q.id, "name": "Email path", "sequence": 1})
        Step.create(
            {
                "chatbot_script_id": branching.id,
                "step_type": "question_email",
                "triggering_answer_ids": [(6, 0, [ans_email.id])],
                "sequence": 20,
            }
        )
        ticket_step = Step.create(
            {
                "chatbot_script_id": branching.id,
                "step_type": "create_ticket",
                "helpdesk_team_id": team.id,
                "sequence": 30,
            }
        )
        # Adding a second answer whose path reaches the ticket without the
        # email step makes the script invalid; saving/writing the script
        # triggers the constraint.
        Answer.create({"script_step_id": q.id, "name": "Skip path", "sequence": 2})
        with self.assertRaises(ValidationError):
            branching.write({"script_step_ids": [(4, ticket_step.id)]})
        with self.assertRaises(ValidationError):
            branching._validate_script_steps()

        # Every branch with its own email before the ticket is accepted.
        good = Script.create({"title": "Branching Good"})
        gq = Step.create(
            {"chatbot_script_id": good.id, "step_type": "question_selection", "sequence": 10}
        )
        ga = Answer.create({"script_step_id": gq.id, "name": "A", "sequence": 1})
        gb = Answer.create({"script_step_id": gq.id, "name": "B", "sequence": 2})
        Step.create(
            {
                "chatbot_script_id": good.id,
                "step_type": "question_email",
                "triggering_answer_ids": [(6, 0, [ga.id])],
                "sequence": 20,
            }
        )
        Step.create(
            {
                "chatbot_script_id": good.id,
                "step_type": "question_email",
                "triggering_answer_ids": [(6, 0, [gb.id])],
                "sequence": 30,
            }
        )
        Step.create(
            {
                "chatbot_script_id": good.id,
                "step_type": "create_ticket",
                "helpdesk_team_id": team.id,
                "sequence": 40,
            }
        )
        good._validate_script_steps()
        self.assertFalse(good._can_create_ticket_without_email())
        self.assertTrue(branching._can_create_ticket_without_email())

        # R35: context-provided default channel is also checked on create.
        private_chan = (
            self.env["discuss.channel"]
            .sudo()
            .create({"name": "Guard Private Room", "channel_type": "group"})
        )
        basic_user = self.env["res.users"].create(
            {
                "name": "Guard Limited Agent",
                "login": "guard_limited_e1a",
                "email": "guard_limited_e1a@example.test",
                "group_ids": [(6, 0, [self.env.ref("helpdesk.group_helpdesk_user").id])],
            }
        )
        Ticket = self.env["helpdesk.ticket"].with_user(basic_user)
        with self.assertRaises(AccessError):
            Ticket.with_context(default_origin_channel_id=private_chan.id).create(
                {"name": "Default Channel Denied", "team_id": team.id}
            )
        # Explicit value still refused.
        with self.assertRaises(AccessError):
            Ticket.create(
                {
                    "name": "Explicit Channel Denied",
                    "team_id": team.id,
                    "origin_channel_id": private_chan.id,
                }
            )
