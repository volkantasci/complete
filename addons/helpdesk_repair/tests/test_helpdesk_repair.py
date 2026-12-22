# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import TransactionCase, new_test_user, tagged  # clean-room bridge


@tagged("post_install", "-at_install")
class TestHelpdeskRepair(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Repair Customer", "email": "repair.customer@example.test"}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Repairable Item",
                "type": "consu",
                "is_storable": True,
                "list_price": 80.0,
            }
        )
        cls.team = cls.env["helpdesk.team"].create(
            {"name": "Repair Desk", "use_product_repairs": True}
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Device does not power on",
                "description": "<p>Customer reports no power.</p>",
                "team_id": cls.team.id,
                "partner_id": cls.partner.id,
            }
        )
        cls.sale_order = cls.env["sale.order"].create(
            {"partner_id": cls.partner.id, "company_id": cls.env.company.id}
        )
        cls.ticket.write({"sale_order_id": cls.sale_order.id})
        warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        cls.picking = cls.env["stock.picking"].create(
            {
                "picking_type_id": warehouse.out_type_id.id,
                "partner_id": cls.partner.id,
                "origin": cls.ticket.display_name,
                "ticket_id": cls.ticket.id,
            }
        )
        cls.ticket.write({"picking_ids": [(4, cls.picking.id)]})

    def _create_repair(self, **extra):
        defaults = self.ticket._prepare_repairs_default_value()
        vals = {"product_id": self.product.id}
        vals.update(extra)
        return (
            self.env["repair.order"]
            .with_context(**defaults)
            .create(vals)
        )

    def test_defaults_creation_and_views(self):
        defaults = self.ticket._prepare_repairs_default_value()
        self.assertEqual(defaults["default_partner_id"], self.partner.id)
        self.assertEqual(defaults["default_ticket_id"], self.ticket.id)
        self.assertEqual(defaults["default_description"], self.ticket.name)
        self.assertEqual(defaults["default_sale_order_id"], self.sale_order.id)
        self.assertEqual(defaults["default_repair_picking_id"], self.picking.id)
        self.assertNotIn("default_user_id", defaults)
        self.assertNotIn("default_team_id", defaults)

        repair = self._create_repair()
        self.assertEqual(repair.ticket_id, self.ticket)
        self.assertEqual(repair.partner_id, self.partner)
        self.assertEqual(repair.description, self.ticket.name)
        self.assertIn("no power", str(repair.internal_notes))
        self.assertEqual(repair.picking_id, self.picking)
        self.assertEqual(repair.sale_order_id, self.sale_order)
        self.assertTrue(repair.message_ids)
        self.assertTrue(
            any(
                self.ticket.display_name in str(message.body or "")
                for message in repair.message_ids
            )
        )
        self.assertTrue(
            any(
                repair.display_name in str(message.body or "")
                for message in self.ticket.message_ids
            )
        )
        self.assertTrue(
            self.env.ref("helpdesk_repair.action_repair_order_form", raise_if_not_found=False)
        )
        action = self.ticket.action_repair_order_form()
        self.assertEqual(action["res_model"], "repair.order")
        self.assertEqual(action["context"]["default_ticket_id"], self.ticket.id)
        self.assertEqual(self.ticket.action_view_repairs()["res_model"], "repair.order")

    def test_status_notification_and_quotation_guard(self):
        repair = self._create_repair()
        repair.write({"state": "done"})
        status_messages = self.ticket.message_ids.filtered(
            lambda message: message.subtype_id.id
            == self.env.ref("helpdesk.mt_ticket_repair_status").id
        )
        self.assertTrue(status_messages)

        non_sales = new_test_user(
            self.env,
            login="repair_nonsales_user",
            groups="helpdesk.group_helpdesk_user",  # clean-room bridge
        )
        quote_repair = self._create_repair(sale_order_id=False)
        action = quote_repair.with_context(default_user_id=non_sales.id).action_create_sale_order()
        self.assertEqual(action.get("res_model"), "sale.order")
        quote = self.env["sale.order"].search(
            [("repair_order_ids", "in", quote_repair.ids)], limit=1
        )
        self.assertTrue(quote)
        self.assertNotEqual(quote.user_id, non_sales)

        sales_user = new_test_user(
            self.env,
            login="repair_sales_user",
            groups="sales_team.group_sale_salesman,helpdesk.group_helpdesk_user",
        )
        quote_repair_2 = self._create_repair(sale_order_id=False)
        quote_repair_2.with_context(default_user_id=sales_user.id).action_create_sale_order()
        quote_2 = self.env["sale.order"].search(
            [("repair_order_ids", "in", quote_repair_2.ids)], limit=1
        )
        self.assertEqual(quote_2.user_id, sales_user)
