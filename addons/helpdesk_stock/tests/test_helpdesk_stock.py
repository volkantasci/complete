# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskStock(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Return Customer", "email": "return.customer@example.test"}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Returnable Item",
                "type": "consu",
                "is_storable": True,
                "list_price": 50.0,
            }
        )
        cls.team = cls.env["helpdesk.team"].create(
            {
                "name": "Returns Desk",
                "use_product_returns": True,
                "use_product_replacements": True,
            }
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Broken item",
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
                            "price_unit": 50.0,
                        },
                    )
                ],
            }
        )
        cls.sale_order.action_confirm()
        cls.delivery = cls.sale_order.picking_ids[:1]
        cls.delivery.action_confirm()
        cls.delivery.move_ids.write({"quantity": 1.0, "picked": True})
        cls.delivery.with_context(skip_backorder=True).button_validate()

    def _return_wizard(self, context=None):
        return (
            self.env["stock.return.picking.helpdesk"]
            .with_context(**(context or {"default_ticket_id": self.ticket.id}))
            .create({})
        )

    def test_fields_and_views(self):
        self.assertIn("picking_ids", self.env["helpdesk.ticket"]._fields)
        self.assertIn("ticket_id", self.env["stock.picking"]._fields)
        self.assertIn("is_replacement", self.env["stock.picking"]._fields)
        for xmlid in (
            "helpdesk_stock.action_stock_return_picking",
            "helpdesk_stock.view_stock_return_picking_form",
            "helpdesk_stock.view_picking_form_helpdesk",
            "helpdesk_stock.helpdesk_ticket_view_form_stock",
            "helpdesk_stock.replacement_creation_picking",
            "helpdesk_stock.replacement_creation_ticket",
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)
        self.assertEqual(self.delivery.state, "done")
        self.assertTrue(self.ticket.has_partner_picking)

    def test_return_wizard_creates_linked_return(self):
        wizard = self._return_wizard()
        self.assertEqual(wizard.ticket_id, self.ticket)
        self.assertIn(self.sale_order, wizard.suitable_sale_order_ids)
        self.assertIn(self.delivery, wizard.suitable_picking_ids)
        self.assertEqual(wizard.sale_order_id, self.sale_order)
        self.assertEqual(wizard.picking_id, self.delivery)
        action = wizard.action_return_picking()
        new_picking = self.env["stock.picking"].browse(action["res_id"])
        self.assertTrue(new_picking.exists())
        self.assertEqual(new_picking.ticket_id, self.ticket)
        self.assertIn(new_picking, self.ticket.picking_ids)
        self.assertEqual(self.ticket.pickings_count, 1)
        self.assertEqual(self.ticket.replacement_count, 0)
        new_picking.action_cancel()
        return_messages = self.ticket.message_ids.filtered(
            lambda message: message.subtype_id.id
            == self.env.ref("helpdesk.mt_ticket_return_status").id
        )
        self.assertTrue(return_messages)

    def test_empty_return_and_multi_ticket_guard(self):
        wizard = self._return_wizard()
        wizard.write({"picking_id": False, "sale_order_id": False})
        action = wizard.action_return_picking()
        new_picking = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(new_picking.state, "draft")
        self.assertEqual(new_picking.ticket_id, self.ticket)
        self.assertEqual(new_picking.partner_id, self.partner)
        self.assertEqual(new_picking.origin, self.ticket.display_name)

        other_ticket = self.env["helpdesk.ticket"].create(
            {
                "name": "Second item",
                "team_id": self.team.id,
                "partner_id": self.partner.id,
            }
        )
        with self.assertRaises(UserError):
            self._return_wizard(
                {
                    "active_model": "helpdesk.ticket",
                    "active_ids": [self.ticket.id, other_ticket.id],
                }
            )

    def test_replacement_creation_and_privacy(self):
        action = self.ticket.action_create_replacement()
        context = action["context"]
        self.assertTrue(context.get("replacement_create_trigger"))
        self.assertTrue(context.get("default_is_replacement"))
        self.assertEqual(context.get("default_ticket_id"), self.ticket.id)
        replacement = (
            self.env["stock.picking"]
            .with_context(**context)
            .create({"partner_id": self.partner.id})
        )
        self.assertTrue(replacement.is_replacement)
        self.assertEqual(replacement.ticket_id, self.ticket)
        self.assertIn(replacement, self.ticket.picking_ids)
        self.assertEqual(self.ticket.replacement_count, 1)
        self.assertEqual(self.ticket.pickings_count, 0)
        self.assertTrue(
            any(
                "replacement delivery" in (message.body or "").lower()
                for message in self.ticket.message_ids
            )
        )
        self.assertTrue(
            any(
                self.ticket.display_name in str(message.body or "")
                for message in replacement.message_ids
            )
        )
        self.team.write({"privacy_visibility": "invited_internal"})
        self.assertEqual(replacement.ticket_visibility, "invited_internal")
        action_view = self.ticket.action_view_replacements()
        self.assertIn(replacement.id, action_view["domain"][0][2])
