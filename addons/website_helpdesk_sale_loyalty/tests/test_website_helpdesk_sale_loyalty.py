# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWebsiteHelpdeskSaleLoyalty(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Share Customer", "email": "share.customer@example.test"}
        )
        cls.team = cls.env["helpdesk.team"].create(
            {"name": "Share Desk", "use_coupons": True}
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Share request",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
            }
        )
        cls.program = cls.env["loyalty.program"].create(
            {
                "name": "Share Coupons",
                "program_type": "coupons",
                "company_id": cls.env.company.id,
            }
        )

    def test_share_link_action(self):
        self.assertTrue(
            self.env.ref(
                "website_helpdesk_sale_loyalty.helpdesk_sale_coupon_generate_view_form_website",
                raise_if_not_found=False,
            )
        )
        wizard = (
            self.env["helpdesk.sale.coupon.generate"]
            .with_context(default_ticket_id=self.ticket.id)
            .create(
                {
                    "program": self.program.id,
                    "valid_until": fields.Date.today() + timedelta(days=15),
                }
            )
        )
        action = wizard.action_coupon_generate_share()
        self.assertEqual(action["res_model"], "coupon.share")
        card = self.ticket.coupon_ids[:1]
        self.assertTrue(card)
        self.assertEqual(card.program_id, self.program)
        self.assertEqual(action["context"]["default_coupon_id"], card.id)
        self.assertIn(card, self.ticket.coupon_ids)
