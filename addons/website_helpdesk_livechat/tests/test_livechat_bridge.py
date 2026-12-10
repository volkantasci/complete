# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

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
