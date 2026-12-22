# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskSaleLoyalty(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Loyalty Customer", "email": "loyalty.customer@example.test"}
        )
        cls.team = cls.env["helpdesk.team"].create(
            {
                "name": "Loyalty Desk",
                "use_coupons": True,
                "use_giftcards": True,
            }
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Loyalty request",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
            }
        )
        cls.coupon_program = cls.env["loyalty.program"].create(
            {
                "name": "Helpdesk Coupons",
                "program_type": "coupons",
                "company_id": cls.env.company.id,
            }
        )
        cls.gift_program = cls.env["loyalty.program"].create(
            {
                "name": "Helpdesk Gift Cards",
                "program_type": "gift_card",
                "company_id": cls.env.company.id,
            }
        )

    def _coupon_wizard(self):
        return (
            self.env["helpdesk.sale.coupon.generate"]
            .with_context(default_ticket_id=self.ticket.id)
            .create({"program": self.coupon_program.id})
        )

    def test_coupon_email_flow_and_mirroring(self):
        wizard = self._coupon_wizard()
        self.assertEqual(wizard.company_id, self.env.company)
        action = wizard.action_coupon_generate_send()
        self.assertEqual(action["res_model"], "mail.compose.message")
        self.assertEqual(action["context"]["from_helpdesk_ticket"], self.ticket.id)
        card = self.ticket.coupon_ids[:1]
        self.assertTrue(card)
        self.assertEqual(card.program_id, self.coupon_program)
        self.assertEqual(card.partner_id, self.partner)
        self.assertAlmostEqual(card.points, wizard.points_granted)
        history = card.history_ids.filtered(
            lambda line: line.order_model == "helpdesk.ticket"
            and line.order_id == self.ticket.id
        )
        self.assertTrue(history)
        self.assertTrue(
            any(card.display_name in str(message.body or "") for message in self.ticket.message_ids)
        )
        self.assertTrue(
            any(self.ticket.display_name in str(message.body or "") for message in card.message_ids)
        )

        composer = (
            self.env["mail.compose.message"]
            .with_context(from_helpdesk_ticket=self.ticket.id)
            .create(
                {
                    "model": "loyalty.card",
                    "res_ids": str([card.id]),
                    "composition_mode": "comment",
                    "body": "<p>Your coupon code is ready.</p>",
                }
            )
        )
        composer.action_send_mail()
        self.assertTrue(
            any(
                "Your coupon code is ready." in str(message.body or "")
                for message in self.ticket.message_ids
            )
        )

    def test_gift_card_generation_and_program_validation(self):
        wizard = (
            self.env["loyalty.generate.wizard"]
            .with_context(default_ticket_id=self.ticket.id)
            .create(
                {
                    "program_id": self.gift_program.id,
                    "points_granted": 50.0,
                    "valid_until": fields.Date.today() + timedelta(days=30),
                    "description": "Gift for your ticket",
                }
            )
        )
        result = wizard.generate_giftcard()
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(result["params"]["next"]["type"], "ir.actions.act_window_close")
        card = self.ticket.coupon_ids.filtered(
            lambda item: item.program_id == self.gift_program
        )
        self.assertEqual(len(card), 1)
        self.assertAlmostEqual(card.points, 50.0)
        self.assertEqual(self.ticket.gift_card_count, 1)
        self.assertTrue(
            any(card.display_name in str(message.body or "") for message in self.ticket.message_ids)
        )
        self.assertTrue(
            any(self.ticket.display_name in str(message.body or "") for message in card.message_ids)
        )

        missing_program = (
            self.env["loyalty.generate.wizard"]
            .with_context(default_ticket_id=self.ticket.id)
            .create({"program_id": False})
        )
        with self.assertRaises(ValidationError):
            missing_program.generate_giftcard()

    def test_ticket_coupon_views_and_counts(self):
        self.assertIn("coupon_ids", self.env["helpdesk.ticket"]._fields)
        for xmlid in (
            "helpdesk_sale_loyalty.helpdesk_sale_coupon_generate_action",
            "helpdesk_sale_loyalty.helpdesk_sale_giftcard_generate_wizard_action",
            "helpdesk_sale_loyalty.loyalty_open_card_action",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)
        wizard = self._coupon_wizard()
        wizard.action_coupon_generate_send()
        card = self.ticket.coupon_ids[:1]
        self.ticket.invalidate_recordset(["coupons_count", "gift_card_count"])
        self.assertEqual(self.ticket.coupons_count, 1)
        action = self.ticket.with_context(program_type="coupons").open_coupons()
        self.assertEqual(action["res_id"], card.id)
        self.assertEqual(action["view_mode"], "form")
