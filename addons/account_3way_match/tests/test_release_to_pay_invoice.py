# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestReleaseToPayInvoice(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create(dict(name='Test Vendor'))
        cls.product_uom = cls.env.ref('uom.product_uom_unit')
        cls.product = cls.env['product.product'].create(dict(
            name='Test Product',
            type='consu',
            uom_id=cls.product_uom.id,
        ))
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'),
            ('company_id', '=', cls.env.company.id),
        ], limit=1)
        cls.currency = cls.env.company.currency_id

    def _create_purchase_order(self, purchase_method='receive', qty=5, price_unit=100.0):
        self.product.purchase_method = purchase_method
        po = self.env['purchase.order'].create(dict(
            partner_id=self.partner.id,
            company_id=self.env.company.id,
            currency_id=self.currency.id,
            order_line=[(0, 0, dict(
                name=self.product.name,
                product_id=self.product.id,
                product_qty=qty,
                uom_id=self.product_uom.id,
                price_unit=price_unit,
                tax_ids=[(6, 0, [])],
            ))],
        ))
        po.button_confirm()
        return po

    def _receive_picking(self, po):
        if hasattr(po, 'picking_ids') and po.picking_ids:
            for picking in po.picking_ids:
                picking.button_validate()
            return po.picking_ids
        for line in po.order_line:
            line.qty_received = line.product_qty
        return po.order_line

    def _create_bill(self, po_line, quantity, price_unit):
        bill = self.env['account.move'].create(dict(
            move_type='in_invoice',
            partner_id=self.partner.id,
            journal_id=self.journal.id,
            currency_id=self.currency.id,
            invoice_date=fields.Date.context_today(self),
            invoice_line_ids=[(0, 0, dict(
                name=self.product.name,
                quantity=quantity,
                price_unit=price_unit,
                purchase_line_id=po_line.id,
            ))],
        ))
        bill.action_post()
        return bill

    def test_01_receive_controlled_no_to_yes(self):
        po = self._create_purchase_order(purchase_method='receive')
        po_line = po.order_line
        bill = self._create_bill(po_line, 5, 100.0)
        self.assertEqual(po_line.qty_received, 0.0)
        self.assertEqual(bill.release_to_pay, 'no')
        self._receive_picking(po)
        self.assertEqual(bill.release_to_pay, 'yes')

    def test_02_receive_controlled_exception_overbill(self):
        po = self._create_purchase_order(purchase_method='receive')
        po_line = po.order_line
        self._receive_picking(po)
        bill = self._create_bill(po_line, 10, 100.0)
        self.assertEqual(bill.release_to_pay, 'exception')

    def test_03_receive_controlled_exception_price_mismatch(self):
        po = self._create_purchase_order(purchase_method='receive')
        po_line = po.order_line
        self._receive_picking(po)
        bill = self._create_bill(po_line, 5, 150.0)
        self.assertEqual(bill.release_to_pay, 'exception')

    def test_04_purchase_controlled(self):
        po = self._create_purchase_order(purchase_method='purchase', qty=10)
        po_line = po.order_line
        self.assertEqual(po_line.qty_received, 0.0)
        bill_one = self._create_bill(po_line, 6, 100.0)
        self.assertEqual(bill_one.release_to_pay, 'yes')
        bill_two = self._create_bill(po_line, 4, 100.0)
        self.assertEqual(bill_two.release_to_pay, 'yes')
        # 10/10 already invoiced: an additional bill for 2 must not be released.
        bill_three = self._create_bill(po_line, 2, 100.0)
        self.assertEqual(bill_three.release_to_pay, 'no')

        other_po = self._create_purchase_order(purchase_method='purchase', qty=5)
        other_line = other_po.order_line
        first_bill = self._create_bill(other_line, 3, 100.0)
        self.assertEqual(first_bill.release_to_pay, 'yes')
        # Partially over-ordered: 3 + 4 = 7 invoiced against an order of 5
        # (7 - 4 = 3 < 5 but 7 > 5) -> exception.
        second_bill = self._create_bill(other_line, 4, 100.0)
        self.assertEqual(second_bill.release_to_pay, 'exception')

    def test_05_unlinked_bill_exception(self):
        expense_account = self.env['account.account'].search([
            ('account_type', '=', 'expense'),
            ('company_ids', 'in', [self.env.company.id]),
        ], limit=1)
        bill = self.env['account.move'].create(dict(
            move_type='in_invoice',
            partner_id=self.partner.id,
            journal_id=self.journal.id,
            currency_id=self.currency.id,
            invoice_date=fields.Date.context_today(self),
            invoice_line_ids=[(0, 0, dict(
                name=self.product.name,
                quantity=1,
                price_unit=100.0,
                account_id=expense_account.id,
            ))],
        ))
        bill.action_post()
        self.assertEqual(bill.release_to_pay, 'exception')

    def test_06_manual_force_override(self):
        po = self._create_purchase_order(purchase_method='receive')
        po_line = po.order_line
        self._receive_picking(po)
        bill = self._create_bill(po_line, 5, 100.0)
        self.assertEqual(bill.release_to_pay, 'yes')
        bill.release_to_pay_manual = 'exception'
        bill.force_release_to_pay = True
        self.assertEqual(bill.release_to_pay, 'exception')

    def test_07_journal_open_action_search_view(self):
        journal = self.journal.with_context(
            action_name='action_move_in_invoice_type',
            search_default_in_invoice=1,
        )
        action = journal.open_action()
        self.assertIsInstance(action, dict)
        expected_view = self.env.ref(
            'account_3way_match.account_invoice_filter_inherit_account_3way_match')
        self.assertEqual(action.get('search_view_id'), expected_view.id)

    def test_08_empty_bill_and_zero_received_overbill(self):
        empty_bill = self.env['account.move'].create(dict(
            move_type='in_invoice',
            partner_id=self.partner.id,
            journal_id=self.journal.id,
            currency_id=self.currency.id,
            invoice_date=fields.Date.context_today(self),
        ))
        self.assertEqual(empty_bill.release_to_pay, 'no')

        po = self._create_purchase_order(purchase_method='receive', qty=5)
        po_line = po.order_line
        self.assertEqual(po_line.qty_received, 0.0)
        overbill = self._create_bill(po_line, 8, 100.0)
        self.assertEqual(overbill.release_to_pay, 'exception')

    def test_09_journal_dashboard_data_batched(self):
        sale_journal = self.env['account.journal'].search([
            ('type', '=', 'sale'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        journals = self.journal | sale_journal
        data = journals._get_journal_dashboard_data_batched()
        self.assertIsInstance(data, dict)
        self.assertNotIn('error', data)
        for journal in journals:
            journal_data = data.get(journal.id)
            if not isinstance(journal_data, dict):
                journal_data = data.get(f'journal_{journal.id}', {})
            self.assertNotIn('error', journal_data)
            self.assertIn('number_draft', journal_data)
            self.assertIn('number_waiting', journal_data)
