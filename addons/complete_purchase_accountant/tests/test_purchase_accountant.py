# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPurchaseAccountant(AccountTestInvoicingCommon):
    _test_user_groups = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.expense_account = cls.company_data['default_account_expense']
        cls.product = cls._create_product(
            name='Purchase Accrual Service',
            type='service',
            purchase_method='receive',
            list_price=100.0,
            standard_price=60.0,
            supplier_taxes_id=[Command.clear()],
        )
        Account = cls.env['account.account'].with_company(cls.company)
        cls.accrual_account = Account.search([
            *Account._check_company_domain(cls.company),
            ('account_type', '=', 'liability_current'),
        ], limit=1)
        cls.product_category.with_company(cls.company).write({
            'property_account_bills_to_receive_id': cls.accrual_account.id,
        })
        cls.accountant = new_test_user(
            cls.env,
            login='pa_accountant',
            groups='base.group_user,account.group_account_user,purchase.group_purchase_user',
            company_id=cls.company.id,
            company_ids=[Command.set([cls.company.id])],
        )

    def _create_order(self, qty=10.0, price_unit=100.0):
        order = self.env['purchase.order'].create({
            'partner_id': self.partner_a.id,
            'order_line': [Command.create({
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': qty,
                'uom_id': self.product.uom_id.id,
                'price_unit': price_unit,
                'tax_ids': [Command.clear()],
            })],
        })
        order.button_confirm()
        return order

    def test_action_open_accrual_wizard_and_server_action(self):
        order = self._create_order()
        line = order.order_line
        action = line.action_open_accrual_wizard()
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'account.accrued.orders.wizard')
        self.assertEqual(action['target'], 'new')
        self.assertEqual(action['views'], [(False, 'form')])
        self.assertEqual(action['view_mode'], 'form')
        context = action['context']
        self.assertEqual(context['active_model'], 'purchase.order.line')
        self.assertEqual(context['active_ids'], line.ids)
        self.assertEqual(context['default_accrual_type'], 'bill_to_receive')
        self.assertEqual(
            context['accrual_entry_date'],
            fields.Date.to_string(fields.Date.context_today(line)),
        )
        self.assertTrue(context['accrual_allow_mixed_currencies'])

        server_action = self.env.ref(
            'purchase.action_accrued_expense_entry_purchase_order_line'
        )
        result = server_action.with_user(self.accountant).with_context(
            active_model='purchase.order.line',
            active_id=line.id,
            active_ids=line.ids,
        ).run()
        self.assertEqual(result['type'], 'ir.actions.act_window')
        self.assertEqual(result['res_model'], 'account.accrued.orders.wizard')
        self.assertEqual(result['context']['active_model'], 'purchase.order.line')
        self.assertEqual(result['context']['active_ids'], line.ids)
        self.assertEqual(result['context']['default_accrual_type'], 'bill_to_receive')

    def test_accrual_entry_and_reversal_exclude_duplicates(self):
        order = self._create_order()
        line = order.order_line
        line.qty_received = 6.0
        self.assertEqual(line.qty_received_manual, 6.0)
        self.assertIn(
            line,
            self.env['purchase.order.line'].search([('bill_to_receive', '=', True)]),
        )
        self.assertEqual(
            self.env['purchase.order.line']._get_accrual_line_ids('bill_to_receive'),
            line,
        )

        wizard_action = line.action_open_accrual_wizard()
        wizard = self.env['account.accrued.orders.wizard'].with_context(
            **wizard_action['context']
        ).create({})
        result = wizard.create_entries()
        moves = self.env['account.move'].search(result['domain'])
        accrual = moves.filtered(lambda move: move.state == 'posted')
        reversal = moves.filtered(lambda move: move.state == 'draft')
        self.assertEqual(len(accrual), 1)
        self.assertEqual(len(reversal), 1)
        self.assertEqual(reversal.reversed_entry_id, accrual)
        today = fields.Date.context_today(line)
        self.assertEqual(accrual.date, today)
        self.assertEqual(reversal.date, today + timedelta(days=1))
        self.assertEqual(reversal.auto_post, 'at_date')
        self.assertEqual(
            accrual.line_ids.filtered(
                lambda item: item.account_id == self.expense_account
            ).debit,
            600.0,
        )
        self.assertEqual(
            accrual.line_ids.filtered(
                lambda item: item.account_id == self.accrual_account
            ).credit,
            600.0,
        )
        line.invalidate_recordset(['accrual_move_ids'])
        self.assertEqual(line.accrual_move_ids, accrual)

        self.assertNotIn(
            line,
            self.env['purchase.order.line']._get_accrual_line_ids('bill_to_receive'),
        )
        self.assertNotIn(
            line,
            self.env['purchase.order.line'].search([('bill_to_receive', '=', True)]),
        )
        duplicate_wizard = self.env['account.accrued.orders.wizard'].with_context(
            **wizard_action['context']
        ).create({})
        with self.assertRaises(UserError):
            duplicate_wizard.create_entries()

    def test_purchase_order_accrual_button(self):
        order = self._create_order()
        self.assertEqual(order.accrual_move_count, 0)
        action = order.action_open_accrual_moves()
        self.assertEqual(action['res_model'], 'account.move')
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['domain'], [('id', 'in', [-1])])
        self.assertEqual(
            action['view_id'][0],
            self.env.ref('account_reports.view_account_move_list_accrual').id,
        )
        self.assertIn("'create': False", action['context'])

        line = order.order_line
        line.qty_received = 4.0
        wizard = self.env['account.accrued.orders.wizard'].with_context(
            **line.action_open_accrual_wizard()['context']
        ).create({})
        result = wizard.create_entries()
        accrual = self.env['account.move'].search(result['domain']).filtered(
            lambda move: move.state == 'posted'
        )
        order.invalidate_recordset(['accrual_move_count'])
        self.assertEqual(order.accrual_move_count, 1)
        action = order.action_open_accrual_moves()
        self.assertEqual(action['domain'], [('id', 'in', accrual.ids)])

        arch = self.env['purchase.order'].get_view(view_type='form')['arch']
        self.assertIn('action_open_accrual_moves', arch)
        self.assertIn('accrual_move_count', arch)
