# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from lxml import etree
from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import Form, TransactionCase, tagged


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

    def test_giftcard_wizard_defaults_ignore_ticket_active_id(self):
        GiftProgram = self.env["loyalty.program"].sudo()
        ticket_program = GiftProgram.create(
            {
                "name": "Ticket Gift Program",
                "program_type": "gift_card",
                "company_id": self.env.company.id,
            }
        )
        explicit_program = GiftProgram.create(
            {
                "name": "Explicit Gift Program",
                "program_type": "gift_card",
                "company_id": self.env.company.id,
            }
        )
        max_program_id = max(GiftProgram.search([]).ids)
        ticket = self.ticket
        while ticket.id <= max_program_id:
            ticket = self.env["helpdesk.ticket"].create(
                {
                    "name": "Gift card ticket after programs",
                    "team_id": self.team.id,
                    "partner_id": self.partner.id,
                }
            )
        self.assertGreater(ticket.id, ticket_program.id)
        ticket.default_giftcard_program_id = ticket_program
        Wizard = self.env["loyalty.generate.wizard"].with_context(
            active_id=ticket.id,
            active_model="helpdesk.ticket",
            default_ticket_id=ticket.id,
        )
        wizard = Wizard.create({})
        self.assertEqual(wizard.ticket_id, ticket)
        self.assertEqual(wizard.program_id, ticket_program)
        explicit = Wizard.with_context(default_program_id=explicit_program.id).create({})
        self.assertEqual(explicit.program_id, explicit_program)
        ticket.default_giftcard_program_id = False
        fallback = Wizard.create({})
        self.assertEqual(fallback.program_id.program_type, "gift_card")
        self.assertTrue(fallback.program_id.active)
        self.assertIn(
            fallback.program_id.company_id.id,
            (ticket.company_id.id, False),
        )
        with Form(
            Wizard,
            view="helpdesk_sale_loyalty.helpdesk_sale_giftcard_generate_wizard_view_form",
        ) as form:
            form.program_id = ticket_program
            form.description = "Gift card for the ticket follow-up"
        self.assertEqual(form.record.program_id, ticket_program)

    def test_giftcard_modal_view_is_primary(self):
        gift_view = self.env.ref(
            "helpdesk_sale_loyalty.helpdesk_sale_giftcard_generate_wizard_view_form"
        )
        self.assertEqual(gift_view.mode, "primary")
        base_view = self.env.ref("loyalty.loyalty_generate_wizard_view_form")
        self.assertNotIn("helpdesk_sale_loyalty", base_view.arch_db or "")
        self.assertNotIn("generate_giftcard", base_view.arch_db or "")

    def test_coupon_modal_single_full_width_group(self):
        view = self.env.ref("helpdesk_sale_loyalty.helpdesk_sale_coupon_generate_view_form")
        sheet = etree.fromstring(view.arch_db).find(".//sheet")
        groups = sheet.findall("group")
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            [field.get("name") for field in groups[0].findall("field")],
            ["program", "valid_until"],
        )
