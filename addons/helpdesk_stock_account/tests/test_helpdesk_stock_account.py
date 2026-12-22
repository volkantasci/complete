# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestHelpdeskStockAccount(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create(
            {"name": "Stock Refund Customer", "email": "stock.refund@example.test"}
        )
        cls.product = cls.env["product.product"].create(
            {
                "name": "Tracked Item",
                "type": "consu",
                "is_storable": True,
                "tracking": "lot",
                "list_price": 100.0,
            }
        )
        cls.service = cls.env["product.product"].create(
            {
                "name": "Installation Service",
                "type": "service",
                "list_price": 20.0,
            }
        )
        cls.lot = cls.env["stock.lot"].create(
            {
                "name": "TRACKED-LOT-001",
                "product_id": cls.product.id,
                "company_id": cls.env.company.id,
            }
        )
        cls.team = cls.env["helpdesk.team"].create(
            {"name": "Stock Refund Desk", "use_credit_notes": True}
        )
        cls.ticket = cls.env["helpdesk.ticket"].create(
            {
                "name": "Tracked refund",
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
                            "product_uom_qty": 5.0,
                            "price_unit": 100.0,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "product_id": cls.service.id,
                            "product_uom_qty": 1.0,
                            "price_unit": 20.0,
                        },
                    ),
                ],
            }
        )
        cls.sale_order.action_confirm()
        cls.delivery = cls.sale_order.picking_ids[:1]
        cls.delivery.action_confirm()
        cls.delivery.action_assign()
        move = cls.delivery.move_ids.filtered(
            lambda item: item.product_id == cls.product
        )[:1]
        move.write({"quantity": 2.0})
        move.move_line_ids.write({"lot_id": cls.lot.id})
        cls.delivery.with_context(skip_backorder=True).button_validate()
        cls.invoice = cls.sale_order._create_invoices()
        cls.invoice.action_post()

    def _reversal_wizard(self):
        reversal = self.env["account.move.reversal"].with_context(
            default_helpdesk_ticket_id=self.ticket.id
        )
        defaults = reversal.default_get(
            list(self.env["account.move.reversal"]._fields)
        )
        return reversal.create(defaults)

    def test_product_and_lot_filtering(self):
        self.assertEqual(self.delivery.state, "done")
        sale_line = self.sale_order.order_line.filtered(
            lambda line: line.product_id == self.product  # clean-room bridge
        )
        self.assertEqual(sale_line.qty_delivered, 2.0)
        wizard = self._reversal_wizard()
        wizard.write({"product_id": self.product.id})
        self.assertIn(self.product, wizard.suitable_product_ids)
        self.assertIn(self.sale_order, wizard.suitable_sale_order_ids)
        self.assertIn(self.invoice, wizard.suitable_move_ids)
        self.assertEqual(wizard.tracking, "lot")
        wizard.write({"lot_id": self.lot.id})
        self.assertEqual(wizard.lot_id, self.lot)

    def test_reverse_filters_product_and_deducts_delivered(self):
        wizard = self._reversal_wizard()
        wizard.write({"product_id": self.product.id})
        self.assertIn(self.invoice, wizard.move_ids)
        wizard.reverse_moves()
        credit_note = wizard.new_move_ids
        self.assertTrue(credit_note)
        self.assertEqual(credit_note.invoice_line_ids.product_id, self.product)
        self.assertEqual(len(credit_note.invoice_line_ids), 1)
        self.assertAlmostEqual(credit_note.invoice_line_ids.quantity, 3.0)
        self.assertIn(credit_note, self.ticket.invoice_ids)

    def test_live_product_selection_preserves_invoices(self):
        reversal = self.env["account.move.reversal"].with_context(
            default_helpdesk_ticket_id=self.ticket.id
        )
        with Form(
            reversal, view="helpdesk_account.view_helpdesk_account_move_reversal"
        ) as form:
            self.assertIn(self.invoice, form.move_ids)
            form.product_id = self.product
            self.assertIn(self.invoice, form.move_ids)
            self.assertEqual(form.helpdesk_sale_order_id, self.sale_order)
