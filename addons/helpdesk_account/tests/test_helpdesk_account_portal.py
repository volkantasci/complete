# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskAccountPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_user = new_test_user(
            cls.env,
            login="portal_refund_user",
            password="portal-refund-pass",
            groups="base.group_portal",
        )
        cls.other_portal_user = new_test_user(
            cls.env,
            login="portal_other_user",
            password="portal-other-pass",
            groups="base.group_portal",
        )
        cls.team = cls.env["helpdesk.team"].create(
            {
                "name": "Portal Refund Desk",
                "privacy_visibility": "portal",
                "use_credit_notes": True,
            }
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Portal refund ticket",
                "team_id": cls.team.id,
                "partner_id": cls.portal_user.partner_id.id,
            }
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Portal Service",
                "type": "service",
                "list_price": 10.0,
            }
        )
        cls.credit_note = cls.env["account.move"].create(
            {
                "move_type": "out_refund",
                "partner_id": cls.portal_user.partner_id.id,
                "ticket_id": cls.ticket.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "quantity": 1.0,
                            "price_unit": 10.0,
                        },
                    )
                ],
            }
        )
        cls.credit_note.action_post()

    def test_portal_sidebar_and_invoice_routes(self):
        self.authenticate("portal_refund_user", "portal-refund-pass")
        response = self.url_open(f"/my/ticket/{self.ticket.id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Credit Note", response.text)
        self.assertIn(f"/my/invoices/{self.credit_note.id}", response.text)

        invoices_response = self.url_open(
            f"/my/tickets/{self.ticket.id}/invoices"
        )
        self.assertEqual(invoices_response.status_code, 200)
        self.assertIn(self.credit_note.name, invoices_response.text)

        self.authenticate("portal_other_user", "portal-other-pass")
        denied = self.url_open(
            f"/my/tickets/{self.ticket.id}/invoices", allow_redirects=False
        )
        self.assertIn(denied.status_code, (302, 303, 403, 404))
