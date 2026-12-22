# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskAccount(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Refund Customer", "email": "refund.customer@example.test"}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Support Service",
                "type": "service",
                "list_price": 100.0,
            }
        )
        cls.team = cls.env["helpdesk.team"].create(
            {"name": "Refund Desk", "use_credit_notes": True}
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Refund request",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
            }
        )
        cls.sale_order = cls.env["sale.order"].create(
            {
                "partner_id": cls.partner.id,
                "company_id": cls.env.company.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 100.0,
                        },
                    )
                ],
            }
        )
        cls.sale_order.action_confirm()
        cls.invoice = cls.sale_order._create_invoices()
        cls.invoice.action_post()

    def _create_reversal_wizard(self):
        reversal = self.env["account.move.reversal"].with_context(
            default_helpdesk_ticket_id=self.ticket.id
        )
        defaults = reversal.default_get(
            list(self.env["account.move.reversal"]._fields)
        )
        return reversal.create(defaults)

    def test_refund_wizard_creates_linked_credit_note(self):
        wizard = self._create_reversal_wizard()
        self.assertEqual(wizard.helpdesk_ticket_id, self.ticket)
        self.assertIn(str(self.ticket.id), wizard.reason)
        self.assertEqual(wizard.helpdesk_sale_order_id, self.sale_order)
        self.assertIn(self.invoice, wizard.move_ids)
        self.assertEqual(wizard.journal_id.type, "sale")

        wizard.reverse_moves()
        credit_note = wizard.new_move_ids
        self.assertTrue(credit_note)
        self.assertTrue(credit_note.ticket_id)
        self.assertEqual(credit_note.ticket_id, self.ticket)
        self.assertIn(credit_note, self.ticket.invoice_ids)
        self.assertTrue(
            any(
                "credit note" in (message.body or "").lower()
                for message in self.ticket.message_ids
            )
        )
        self.assertTrue(
            any(
                self.ticket._get_html_link().replace('"', '') in str(message.body or "")
                or self.ticket.display_name in str(message.body or "")
                for message in credit_note.message_ids
            )
        )
        credit_note.action_post()
        status_messages = self.ticket.message_ids.filtered(
            lambda message: message.subtype_id.id
            == self.env.ref("helpdesk.mt_ticket_refund_status").id
        )
        self.assertTrue(status_messages)

    def test_zero_line_guard_and_empty_invoice_fallback(self):
        empty_refund = self.env["account.move"].create(
            {
                "move_type": "out_refund",
                "partner_id": self.partner.id,
                "ticket_id": self.ticket.id,
            }
        )
        with self.assertRaises(UserError):
            empty_refund.write({"ref": "No lines"})

        wizard = self._create_reversal_wizard()
        wizard.write({"move_ids": [(5, 0, 0)]})
        action = wizard.reverse_moves()
        self.assertEqual(action["res_model"], "account.move")
        context = action["context"]
        self.assertEqual(context.get("default_move_type"), "out_refund")
        self.assertEqual(context.get("default_ticket_id"), self.ticket.id)
        self.assertEqual(context.get("default_partner_id"), self.partner.id)
        self.assertTrue(context.get("default_journal_id"))

    def test_smart_buttons_and_ticket_link(self):
        ticket_action = self.ticket.action_view_credit_notes()
        self.assertEqual(ticket_action["res_model"], "account.move")
        self.assertEqual(ticket_action["context"].get("create"), False)
        ticket = self.ticket
        refund = self.env["account.move"].create(
            {
                "move_type": "out_refund",
                "partner_id": self.partner.id,
                "ticket_id": ticket.id,
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "quantity": 1.0,
                            "price_unit": 100.0,
                        },
                    )
                ],
            }
        )
        ticket.invalidate_recordset(["invoice_ids", "invoices_count"])
        self.assertEqual(ticket.invoices_count, 1)
        action = ticket.action_view_credit_notes()
        self.assertEqual(action.get("res_id"), refund.id)
        link_action = refund.action_view_helpdesk_ticket()
        self.assertEqual(link_action.get("res_id"), ticket.id)
        self.assertIn(
            "account.move.reversal",
            [
                self.env.ref("helpdesk_account.view_helpdesk_account_move_reversal").model
            ],
        )
        self.assertTrue(
            self.env.ref("helpdesk_account.view_move_form_helpdesk", raise_if_not_found=False)
        )

    def test_refund_view_is_primary_and_scoped(self):
        view = self.env.ref("helpdesk_account.view_helpdesk_account_move_reversal")
        self.assertEqual(view.mode, "primary")
        standard_arch = self.env["account.move.reversal"].get_view(
            view_id=self.env.ref("account.view_account_move_reversal").id,
            view_type="form",
        )["arch"]
        self.assertNotIn("helpdesk_sale_order_id", standard_arch)
        helpdesk_arch = self.env["account.move.reversal"].get_view(
            view_id=view.id,
            view_type="form",
        )["arch"]
        self.assertIn("helpdesk_sale_order_id", helpdesk_arch)
