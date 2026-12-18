# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestPosSettleDue(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.income = cls.env['account.account'].search(
            [('account_type', '=', 'income')], limit=1,
        )
        cls.sale_journal = cls.env['account.journal'].search(
            [('type', '=', 'sale'), ('company_id', '=', cls.company.id)], limit=1,
        )
        cls.bank_journal = cls.env['account.journal'].create({
            'name': 'POS Bank Test', 'code': 'BNKS', 'type': 'bank',
            'company_id': cls.company.id,
        })
        cls.cash_journal = cls.env['account.journal'].create({
            'name': 'POS Cash Test', 'code': 'CSHS', 'type': 'cash',
            'company_id': cls.company.id,
        })
        cls.outstanding = cls.env['account.account'].create({
            'name': 'POS Outstanding Test', 'code': 'OBKS',
            'account_type': 'asset_current',
        })
        cls.cash_pm = cls.env['pos.payment.method'].create({
            'name': 'Cash', 'type': 'cash', 'journal_id': cls.cash_journal.id,
            'company_id': cls.company.id,
        })
        cls.bank_pm = cls.env['pos.payment.method'].create({
            'name': 'Card', 'type': 'bank', 'journal_id': cls.bank_journal.id,
            'outstanding_account_id': cls.outstanding.id,
            'company_id': cls.company.id,
        })
        cls.pay_later_pm = cls.env['pos.payment.method'].create({
            'name': 'Customer Account', 'type': 'pay_later',
            'company_id': cls.company.id,
        })
        cls.config = cls.env['pos.config'].create({
            'name': 'Settle Due Test Shop',
            'journal_id': cls.sale_journal.id,
            'payment_method_ids': [Command.set([
                cls.cash_pm.id, cls.bank_pm.id, cls.pay_later_pm.id,
            ])],
        })
        cls.product = cls.env['product.product'].create({
            'name': 'Settle Test Product', 'type': 'consu', 'list_price': 20.0,
            'available_in_pos': True, 'taxes_id': [Command.clear()],
        })
        cls.pos_user = cls.env['res.users'].create({
            'name': 'POS Cashier Settle', 'login': 'pos_cashier_settle',
            'group_ids': [Command.set([
                cls.env.ref('base.group_user').id,
                cls.env.ref('point_of_sale.group_pos_user').id,
            ])],
            'company_id': cls.company.id,
            'company_ids': [Command.set([cls.company.id])],
        })
        cls.accounting_user = cls.env['res.users'].create({
            'name': 'POS Accountant Settle', 'login': 'pos_accountant_settle',
            'group_ids': [Command.set([
                cls.env.ref('base.group_user').id,
                cls.env.ref('point_of_sale.group_pos_user').id,
                cls.env.ref('account.group_account_invoice').id,
            ])],
            'company_id': cls.company.id,
            'company_ids': [Command.set([cls.company.id])],
        })

    # ------------------------------------------------------------------ helpers
    def _create_partner(self, name, **extra):
        values = {'name': name}
        values.update(extra)
        return self.env['res.partner'].create(values)

    def _create_invoice(self, partner, amount, move_type='out_invoice', **extra):
        values = {
            'move_type': move_type,
            'partner_id': partner.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({
                'name': 'Line', 'quantity': 1, 'price_unit': amount,
                'account_id': self.income.id, 'tax_ids': [Command.clear()],
            })],
        }
        values.update(extra)
        invoice = self.env['account.move'].create(values)
        invoice.action_post()
        return invoice

    def _create_session(self):
        session = self.env['pos.session'].create({
            'config_id': self.config.id,
            'user_id': self.env.uid,
        })
        session.set_opening_control(0, False)
        return session

    def _create_order(self, session, partner, amount=40.0, pay_later=True, to_invoice=False):
        order = self.env['pos.order'].create({
            'session_id': session.id,
            'company_id': self.company.id,
            'config_id': self.config.id,
            'partner_id': partner.id,
            'state': 'draft',
            'amount_tax': 0.0,
            'amount_total': amount,
            'amount_paid': 0.0,
            'amount_return': 0.0,
            'to_invoice': to_invoice,
            'lines': [Command.create({
                'product_id': self.product.id,
                'qty': 1,
                'price_unit': amount,
                'price_subtotal': amount,
                'price_subtotal_incl': amount,
                'tax_ids': [Command.clear()],
            })],
        })
        if pay_later:
            order.add_payment({
                'pos_order_id': order.id,
                'payment_method_id': self.pay_later_pm.id,
                'amount': amount,
            })
        order.state = 'paid'
        order._compute_prices()
        return order

    # ------------------------------------------------------------------ balances
    def test_receivable_balance_fields(self):
        partner = self._create_partner('Balance Customer')
        contact = self._create_partner('Balance Contact', parent_id=partner.id, type='contact')
        overdue_date = fields.Date.today() - timedelta(days=10)
        inv = self._create_invoice(
            partner, 120.0, invoice_date_due=overdue_date,
        )
        partial = self._create_invoice(partner, 100.0, invoice_date_due=
                                       fields.Date.today() + timedelta(days=20))
        credit = self._create_invoice(partner, 30.0, move_type='out_refund')
        receipt = self._create_invoice(partner, 50.0, move_type='out_receipt')
        self.assertEqual(inv.payment_state, 'not_paid')
        self.assertEqual(partial.payment_state, 'not_paid')
        self.assertEqual(credit.payment_state, 'not_paid')
        self.assertEqual(receipt.payment_state, 'not_paid')
        self.assertAlmostEqual(partner.total_due, 240.0, places=2)
        self.assertAlmostEqual(partner.total_overdue, 120.0, places=2)
        self.assertAlmostEqual(partner.total_all_due, 240.0, places=2)
        self.assertAlmostEqual(partner.total_all_due_abs, 240.0, places=2)
        self.assertAlmostEqual(partner.total_all_overdue, 120.0, places=2)
        self.assertAlmostEqual(partner.invoices_amount_due, 240.0, places=2)
        self.assertAlmostEqual(contact.total_due, 240.0, places=2)
        self.assertAlmostEqual(contact.invoices_amount_due, 240.0, places=2)
        self.assertAlmostEqual(contact.total_overdue, 120.0, places=2)

    def test_balance_fields_access_restricted(self):
        partner = self._create_partner('Access Customer')
        self._create_invoice(partner, 80.0)
        with self.assertRaises(AccessError):
            partner.with_user(self.pos_user).read(['total_due'])
        with self.assertRaises(AccessError):
            partner.with_user(self.pos_user).read(['invoices_amount_due'])
        allowed = partner.with_user(self.accounting_user)
        self.assertAlmostEqual(allowed.total_due, 80.0, places=2)
        self.assertAlmostEqual(allowed.invoices_amount_due, 80.0, places=2)
        with self.assertRaises(AccessError):
            partner.with_user(self.pos_user).get_total_due()

    # ------------------------------------------------------------------ POS data
    def test_pos_data_gating_and_config_view(self):
        partner = self._create_partner('Data Customer')
        session = self._create_session()
        auth_fields = self.env['res.partner'].with_user(
            self.accounting_user
        )._load_pos_data_fields(self.config)
        for field_name in (
            'credit_limit', 'use_partner_credit_limit', 'show_credit_limit',
            'commercial_partner_id', 'invoices_amount_due', 'total_due',
            'total_overdue', 'total_all_due', 'total_all_due_abs', 'total_all_overdue',
        ):
            self.assertIn(field_name, auth_fields)
        plain_fields = self.env['res.partner'].with_user(
            self.pos_user
        )._load_pos_data_fields(self.config)
        self.assertNotIn('total_due', plain_fields)
        self.assertNotIn('credit_limit', plain_fields)
        self.assertNotIn('invoices_amount_due', plain_fields)
        auth_models = self.env['pos.session'].with_user(
            self.accounting_user
        )._load_pos_data_models(self.config)
        plain_models = self.env['pos.session'].with_user(
            self.pos_user
        )._load_pos_data_models(self.config)
        self.assertIn('account.move', auth_models)
        self.assertNotIn('account.move', plain_models)
        company_fields = self.env['res.company'].with_user(
            self.accounting_user
        )._load_pos_data_fields(self.config)
        self.assertIn('account_use_credit_limit', company_fields)
        self.assertNotIn('account_use_credit_limit', self.env['res.company'].with_user(
                         self.pos_user)._load_pos_data_fields(self.config))
        view_id = self.env.ref('pos_settle_due.due_account_move_list_view').id
        config_payload = self.env['pos.config'].with_user(
            self.accounting_user
        )._load_pos_data_read(self.config.with_user(self.accounting_user), self.config)
        self.assertEqual(config_payload[0]['_due_account_move_list_view_id'], view_id)
        self.assertEqual(config_payload[0]['due_account_move_list_view_id'], view_id)
        plain_config = self.env['pos.config'].with_user(self.pos_user)
        plain_payload = plain_config._load_pos_data_read(plain_config, self.config)
        for record in plain_payload:
            self.assertNotIn('_due_account_move_list_view_id', record)
            self.assertNotIn('due_account_move_list_view_id', record)
        plain_data = self.env['pos.session'].with_user(self.pos_user).browse(
            session.id,
        ).load_data({})
        self.assertNotIn('account.move', plain_data)
        self.assertNotIn('total_due', plain_data['res.partner']['fields'])
        self.assertNotIn('credit_limit', plain_data['res.partner']['fields'])
        # customer records in the payload do not carry due balances
        for record in plain_data['res.partner']['records']:
            self.assertNotIn('total_due', record)
        self._create_invoice(partner, 60.0)
        auth_data = self.env['pos.session'].with_user(self.accounting_user).browse(
            session.id,
        ).load_data({})
        self.assertIn('account.move', auth_data)
        self.assertIn('total_due', auth_data['res.partner']['fields'])
        self.assertIn('account_use_credit_limit', auth_data['res.company']['fields'])
        config_record = auth_data['pos.config']['records'][0]
        self.assertEqual(config_record['due_account_move_list_view_id'], view_id)

    def test_pos_data_read_converts_config_currency(self):
        eur = self.env.ref('base.EUR')
        eur.active = True
        usd = self.company.currency_id
        self.env['res.currency.rate'].create({
            'name': fields.Date.today(),
            'currency_id': eur.id,
            'rate': 2.0,
            'company_id': self.company.id,
        })
        eur_sale = self.env['account.journal'].create({
            'name': 'EUR Sales Test', 'code': 'EURO', 'type': 'sale',
            'company_id': self.company.id, 'currency_id': eur.id,
        })
        eur_cash_journal = self.env['account.journal'].create({
            'name': 'EUR Cash Test', 'code': 'EURC', 'type': 'cash',
            'company_id': self.company.id,
        })
        eur_cash_pm = self.env['pos.payment.method'].create({
            'name': 'EUR Cash', 'type': 'cash', 'journal_id': eur_cash_journal.id,
            'company_id': self.company.id,
        })
        eur_bank_pm = self.env['pos.payment.method'].create({
            'name': 'EUR Card', 'type': 'bank', 'journal_id': self.bank_journal.id,
            'outstanding_account_id': self.outstanding.id,
            'company_id': self.company.id,
        })
        eur_config = self.env['pos.config'].create({
            'name': 'EUR Settle Shop', 'journal_id': eur_sale.id,
            'payment_method_ids': [Command.set([eur_cash_pm.id, eur_bank_pm.id])],
        })
        self.assertEqual(eur_config.currency_id, eur)
        partner = self._create_partner('Currency Customer')
        self._create_invoice(partner, 120.0)
        records = partner.with_user(self.accounting_user)._load_pos_data_read(
            partner.with_user(self.accounting_user), eur_config,
        )
        expected = usd._convert(120.0, eur, self.company, fields.Date.today())
        self.assertAlmostEqual(records[0]['total_due'], expected, places=2)
        self.assertEqual(partner.total_due, 120.0)

    # ------------------------------------------------------------------ settlement
    def test_settle_invoices_sequential_and_credit_note(self):
        session = self._create_session()
        partner = self._create_partner('Settle Customer')
        inv1 = self._create_invoice(partner, 120.0)
        inv2 = self._create_invoice(partner, 100.0)
        result = (inv1 | inv2).settle_invoices_from_pos(
            payment_lines=[
                {'payment_method_id': self.bank_pm.id, 'amount': 150.0},
                {'payment_method_id': self.cash_pm.id, 'amount': 70.0},
            ],
            partner_id=partner.id,
            session_id=session.id,
        )
        self.assertEqual(set(result['reconciled_invoice_ids']), {inv1.id, inv2.id})
        self.assertTrue(result['payment_line_ids'])
        inv1.invalidate_recordset()
        inv2.invalidate_recordset()
        self.assertEqual(inv1.payment_state, 'paid')
        self.assertEqual(inv2.payment_state, 'paid')
        self.assertAlmostEqual(inv1.amount_residual, 0.0, places=2)
        self.assertAlmostEqual(inv2.amount_residual, 0.0, places=2)
        self.assertAlmostEqual(partner.total_due, 0.0, places=2)
        payment_lines = self.env['account.move.line'].browse(result['payment_line_ids'])
        self.assertTrue(all(line.reconciled for line in payment_lines))
        # mixed credit note offsets invoice
        inv3 = self._create_invoice(partner, 90.0)
        credit = self._create_invoice(partner, 30.0, move_type='out_refund')
        result2 = (inv3 | credit).settle_invoices_from_pos(
            payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 60.0}],
            partner_id=partner.id,
            session_id=session.id,
        )
        inv3.invalidate_recordset()
        credit.invalidate_recordset()
        self.assertEqual(inv3.payment_state, 'paid')
        self.assertEqual(credit.payment_state, 'paid')
        self.assertTrue(result2['payment_line_ids'])
        self.assertAlmostEqual(partner.total_due, 0.0, places=2)

    def test_settle_invoices_partial_payment(self):
        session = self._create_session()
        partner = self._create_partner('Partial Customer')
        inv = self._create_invoice(partner, 100.0)
        (inv).settle_invoices_from_pos(
            payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 40.0}],
            partner_id=partner.id,
            session_id=session.id,
        )
        inv.invalidate_recordset()
        self.assertEqual(inv.payment_state, 'partial')
        self.assertAlmostEqual(inv.amount_residual, 60.0, places=2)
        self.assertAlmostEqual(partner.total_due, 60.0, places=2)

    def test_settle_invoices_rejections(self):
        session = self._create_session()
        partner = self._create_partner('Reject Customer')
        inv = self._create_invoice(partner, 50.0)
        with self.assertRaises(UserError):
            inv.settle_invoices_from_pos(
                payment_lines=[{'payment_method_id': self.pay_later_pm.id, 'amount': 50.0}],
                partner_id=partner.id,
                session_id=session.id,
            )
        with self.assertRaises(UserError):
            inv.settle_invoices_from_pos(
                payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 0.0}],
                partner_id=partner.id,
                session_id=session.id,
            )
        with self.assertRaises(UserError):
            inv.settle_invoices_from_pos(
                payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': -5.0}],
                partner_id=partner.id,
                session_id=session.id,
            )
        other = self._create_partner('Other Customer')
        with self.assertRaises(UserError):
            inv.settle_invoices_from_pos(
                payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 50.0}],
                partner_id=other.id,
                session_id=session.id,
            )
        with self.assertRaises(AccessError):
            inv.with_user(self.pos_user).settle_invoices_from_pos(
                payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 50.0}],
                partner_id=partner.id,
                session_id=session.id,
            )
        with self.assertRaises(UserError):
            inv.settle_invoices_from_pos(
                payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 50.0}],
                partner_id=partner.id,
                session_id=session.id + 999999,
            )

    def test_settle_closed_pos_session_transfer_lines(self):
        session = self._create_session()
        partner = self._create_partner('POS Transfer Customer')
        order = self._create_order(session, partner, amount=40.0)
        session.close_session_from_ui({})
        self.assertEqual(session.state, 'closed')
        order.invalidate_recordset()
        transfer_lines = self.env['account.move.line'].search([
            ('partner_id', '=', partner.id),
            ('account_id.account_type', '=', 'asset_receivable'),
            ('reconciled', '=', False),
            ('parent_state', '=', 'posted'),
        ])
        self.assertTrue(transfer_lines, 'POS closing should leave a transfer receivable line')
        self.assertAlmostEqual(partner.total_due, 40.0, places=2)
        settlement_session = self._create_session()
        selected_moves = order.account_move
        self.assertTrue(selected_moves)
        (selected_moves).settle_invoices_from_pos(
            payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 40.0}],
            partner_id=partner.id,
            session_id=settlement_session.id,
        )
        transfer_lines.invalidate_recordset()
        self.assertTrue(all(line.reconciled for line in transfer_lines))
        self.assertAlmostEqual(partner.total_due, 0.0, places=2)

    def test_settle_xmlid_transfer_entry_directly(self):
        session = self._create_session()
        partner = self._create_partner('POS Entry Customer')
        self._create_order(session, partner, amount=55.0)
        session.close_session_from_ui({})
        entry = self.env['account.move'].search([
            ('move_type', '=', 'entry'),
            ('line_ids.partner_id', '=', partner.id),
            ('line_ids.account_id.account_type', '=', 'asset_receivable'),
            ('line_ids.reconciled', '=', False),
            ('state', '=', 'posted'),
        ], limit=1)
        self.assertTrue(entry)
        second_session = self._create_session()
        entry.settle_invoices_from_pos(
            payment_lines=[{'payment_method_id': self.cash_pm.id, 'amount': 55.0}],
            partner_id=partner.id,
            session_id=second_session.id,
        )
        self.assertAlmostEqual(partner.total_due, 0.0, places=2)

    # ------------------------------------------------------------------ deposits
    def test_deposit_money_from_pos(self):
        session = self._create_session()
        partner = self._create_partner('Deposit Customer')
        inv = self._create_invoice(partner, 100.0)
        result = partner.deposit_money_from_pos(
            [{'payment_method_id': self.bank_pm.id, 'amount': 75.0}],
            session.id,
        )
        self.assertEqual(result['partner_id'], partner.id)
        self.assertAlmostEqual(result['amount'], 75.0, places=2)
        self.assertTrue(result['payment_line_ids'])
        self.assertAlmostEqual(partner.total_due, 25.0, places=2)
        inv.invalidate_recordset()
        self.assertAlmostEqual(inv.amount_residual, 100.0, places=2)
        payment_lines = self.env['account.move.line'].browse(result['payment_line_ids'])
        self.assertTrue(all(line.balance < 0 for line in payment_lines))
        self.assertTrue(all(line.move_id.state == 'posted' for line in payment_lines))
        # cash deposit on a contact books to the commercial partner
        company_partner = self._create_partner('Deposit Company', is_company=True)
        contact = self._create_partner(
            'Deposit Contact', parent_id=company_partner.id, type='contact',
        )
        cash_result = contact.deposit_money_from_pos(
            payment_lines=[{'payment_method_id': self.cash_pm.id, 'amount': 20.0}],
            session_id=session.id,
        )
        self.assertEqual(cash_result['commercial_partner_id'], company_partner.id)
        cash_lines = self.env['account.move.line'].browse(cash_result['payment_line_ids'])
        self.assertEqual(cash_lines.partner_id, company_partner)
        self.assertAlmostEqual(company_partner.total_due, -20.0, places=2)
        self.assertAlmostEqual(
            contact.deposit_money_from_pos(
                payment_lines=[{'payment_method_id': self.bank_pm.id, 'amount': 100.0}],
                session_id=session.id,
            )['amount'],
            100.0,
        )

    def test_deposit_money_rejections(self):
        session = self._create_session()
        partner = self._create_partner('Deposit Reject')
        with self.assertRaises(UserError):
            partner.deposit_money_from_pos(
                [{'payment_method_id': self.pay_later_pm.id, 'amount': 10.0}],
                session.id,
            )
        with self.assertRaises(UserError):
            partner.deposit_money_from_pos(
                [{'payment_method_id': self.bank_pm.id, 'amount': 0.0}],
                session.id,
            )
        with self.assertRaises(UserError):
            partner.deposit_money_from_pos(
                [{'payment_method_id': self.bank_pm.id, 'amount': -10.0}],
                session.id,
            )
        with self.assertRaises(AccessError):
            partner.with_user(self.pos_user).deposit_money_from_pos(
                [{'payment_method_id': self.bank_pm.id, 'amount': 10.0}],
                session.id,
            )
        session.close_session_from_ui({})
        with self.assertRaises(UserError):
            partner.deposit_money_from_pos(
                [{'payment_method_id': self.bank_pm.id, 'amount': 10.0}],
                session.id,
            )

    def test_get_total_due_payload(self):
        session = self._create_session()
        partner = self._create_partner('Payload Customer')
        overdue_date = fields.Date.today() - timedelta(days=5)
        self._create_invoice(partner, 100.0, invoice_date_due=overdue_date)
        values = partner.with_user(self.accounting_user).get_total_due(self.config.id)
        self.assertAlmostEqual(values['total_due'], 100.0, places=2)
        self.assertAlmostEqual(values['total_overdue'], 100.0, places=2)
        self.assertAlmostEqual(values['total_all_due'], 100.0, places=2)
        self.assertAlmostEqual(values['invoices_amount_due'], 100.0, places=2)
        self.assertTrue(session)

    def test_rpc_argument_shapes_and_fresh_balances(self):
        from odoo.service.model import call_kw

        session = self._create_session()
        partner = self._create_partner('RPC Customer')
        second = self._create_partner('RPC Second')
        # Prime partner caches before posting, as a long-lived POS request would.
        partner.read(['total_due', 'invoices_amount_due'])
        inv = self._create_invoice(partner, 85.0)
        payload = call_kw(
            self.env['res.partner'].with_user(self.accounting_user),
            'get_total_due',
            [[partner.id], self.config.id],
            {},
        )
        self.assertNotIn('id', payload)
        self.assertAlmostEqual(payload['total_due'], 85.0, places=2)
        self.assertAlmostEqual(payload['invoices_amount_due'], 85.0, places=2)
        second_inv = self._create_invoice(second, 30.0)
        multi = call_kw(
            self.env['res.partner'].with_user(self.accounting_user),
            'get_total_due',
            [[partner.id, second.id], self.config.id],
            {},
        )
        self.assertEqual(set(multi), {partner.id, second.id})
        self.assertAlmostEqual(multi[partner.id]['total_due'], 85.0, places=2)
        self.assertAlmostEqual(multi[second.id]['total_due'], 30.0, places=2)
        rows = call_kw(
            self.env['account.move'].with_user(self.accounting_user),
            'read',
            [[inv.id, second_inv.id], ['name', 'move_type', 'amount_residual']],
            {},
        )
        self.assertEqual({row['id'] for row in rows}, {inv.id, second_inv.id})
        # load_data recomputes fresh balances for the accounting cashier.
        loaded = self.env['pos.session'].with_user(self.accounting_user).browse(
            session.id,
        ).load_data({})
        read_partner = next(
            record for record in loaded['res.partner']['records'] if record['id'] == partner.id
        )
        self.assertAlmostEqual(read_partner['total_due'], 85.0, places=2)
        config_record = loaded['pos.config']['records'][0]
        self.assertEqual(
            config_record['_due_account_move_list_view_id'],
            self.env.ref('pos_settle_due.due_account_move_list_view').id,
        )
        # Frontend-shaped RPC calls for settlement and deposit.
        settled = call_kw(
            self.env['account.move'].with_user(self.accounting_user),
            'settle_invoices_from_pos',
            [
                [inv.id],
                [{'payment_method_id': self.bank_pm.id, 'amount': 85.0}],
                partner.id,
                session.id,
            ],
            {},
        )
        self.assertEqual(settled['reconciled_invoice_ids'], [inv.id])
        deposited = call_kw(
            self.env['res.partner'].with_user(self.accounting_user),
            'deposit_money_from_pos',
            [[partner.id], [{'payment_method_id': self.cash_pm.id, 'amount': 25.0}], session.id],
            {},
        )
        self.assertAlmostEqual(deposited['amount'], 25.0, places=2)
        self.assertEqual(deposited['partner_id'], partner.id)
        self.assertAlmostEqual(partner.total_due, -25.0, places=2)