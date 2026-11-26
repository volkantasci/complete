# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The cheque and note portfolio on a TRY company with the Community chart ``tr``."""
from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import format_date, formatLang, mute_logger
from psycopg2 import IntegrityError

DAY1 = date(2026, 3, 2)
DAY2 = date(2026, 4, 1)


@tagged('post_install', '-at_install')
class TestTrChequePortfolio(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.try_currency = cls.env.ref('base.TRY')
        cls.usd = cls.env.ref('base.USD')
        (cls.try_currency | cls.usd).active = True
        cls.company = cls._tr_company('Portföy Deneme A.Ş.')
        cls.company_b = cls._tr_company('Başka Firma A.Ş.')
        cls.env.user.company_ids |= cls.company | cls.company_b
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id],
                                        lang='en_US'))
        # 1 USD = 40 TRY on DAY1, 50 TRY on DAY2: in Odoo 20 a rate dated D applies to the
        # days after D
        cls.env['res.currency.rate'].create([
            {'name': date(2026, 3, 1), 'rate': 0.025, 'currency_id': cls.usd.id,
             'company_id': cls.company.id},
            {'name': date(2026, 3, 31), 'rate': 0.02, 'currency_id': cls.usd.id,
             'company_id': cls.company.id},
        ])
        cls.customer = cls.env['res.partner'].create({'name': 'Alıcı Ltd.'})
        cls.customer2 = cls.env['res.partner'].create({'name': 'İkinci Alıcı Ltd.'})
        cls.supplier = cls.env['res.partner'].create({'name': 'Satıcı Ltd.'})
        Journal = cls.env['account.journal']
        cls.bank = Journal.search([('company_id', '=', cls.company.id),
                                   ('type', '=', 'bank')], limit=1)
        cls.cash = Journal.search([('company_id', '=', cls.company.id),
                                   ('type', '=', 'cash')], limit=1)
        cls.user = new_test_user(
            cls.env, login='tr_cheque_billing',
            groups='base.group_user,account.group_account_invoice', lang='en_US',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.env = cls.env(user=cls.user)

    @classmethod
    def _tr_company(cls, name):
        company = cls.env['res.company'].create({
            'name': name, 'country_id': cls.env.ref('base.tr').id,
            'currency_id': cls.env.ref('base.TRY').id})
        cls.env.user.company_ids |= company
        cls.env['account.chart.template'].try_loading('tr', company=company,
                                                      install_demo=False)
        return company

    # -- helpers --------------------------------------------------------------------------------

    def doc(self, number, amount, due, kind='cheque', direction='received', currency=None,
            company=None, **values):
        company = company or self.company
        return self.env['complete.tr.cheque'].with_company(company).create({
            'name': number, 'amount': amount, 'due_date': due, 'kind': kind,
            'direction': direction, 'company_id': company.id,
            'currency_id': (currency or self.try_currency).id, 'bank_name': 'Ziraat',
            **values})

    def bordro(self, operation, documents, day=DAY1, post=True, **values):
        bordro = self.env['complete.tr.cheque.bordro'].create({
            'operation': operation, 'date': day, 'company_id': self.company.id,
            'document_ids': [Command.set(documents.ids)], **values})
        if post:
            bordro.action_tr_post()
        return bordro

    def lines(self, move):
        """(code, debit, credit, amount in currency, currency) of each line, sorted."""
        return sorted(
            (line.account_id.with_company(move.company_id).code, line.debit, line.credit,
             line.amount_currency, line.currency_id.name)
            for line in move.line_ids)

    def code(self, account):
        return account.with_company(self.company).code

    @property
    def bank_code(self):
        account = self.bank.inbound_payment_method_line_ids.payment_account_id[:1] \
            or self.bank.default_account_id
        return self.code(account)

    @property
    def cash_code(self):
        return self.code(self.cash.default_account_id)

    def received(self, number='C-1', amount=1000.0, due=date(2026, 5, 4), **values):
        document = self.doc(number, amount, due, **values)
        self.bordro('receive', document, partner_id=self.customer.id)
        return document

    # -- settings -------------------------------------------------------------------------------

    def test_01_default_accounts(self):
        company = self.company
        self.assertEqual(
            [self.code(company[f]) for f in (
                'tr_chq_portfolio_account_id', 'tr_chq_collection_account_id',
                'tr_chq_collateral_account_id', 'tr_chq_unpaid_account_id',
                'tr_note_portfolio_account_id', 'tr_note_collection_account_id',
                'tr_note_collateral_account_id', 'tr_note_unpaid_account_id',
                'tr_chq_issued_account_id', 'tr_note_issued_account_id')],
            ['101001', '101002', '101003', '128001', '121001', '121002', '121003', '128002',
             '103000', '321000'])
        self.assertEqual(company.tr_chq_journal_id.code, 'CSI')
        self.assertEqual(company.tr_chq_journal_id.type, 'general')
        self.assertEqual(self.code(company.tr_chq_portfolio_account_id.parent_id),
                         self.code(self.env['account.chart.template'].with_company(company)
                                   .ref('tr101').parent_id))
        # a second run creates nothing new
        before = self.env['account.account'].sudo().search_count([])
        company.sudo()._tr_chq_setup()
        self.assertEqual(self.env['account.account'].sudo().search_count([]), before)

    # -- the entry of every operation -----------------------------------------------------------

    def test_10_receive_two_cheques(self):
        first = self.doc('C-1', 1000.0, date(2026, 4, 1), drawer='Keşideci A')
        second = self.doc('C-2', 3000.0, date(2026, 5, 2))
        bordro = self.bordro('receive', first | second, partner_id=self.customer.id)
        self.assertEqual(bordro.state, 'posted')
        self.assertTrue(bordro.name.startswith('BRD/2026/'))
        self.assertEqual(bordro.move_id.journal_id, self.company.tr_chq_journal_id)
        self.assertEqual(bordro.move_id.state, 'posted')
        self.assertEqual(self.lines(bordro.move_id), [
            ('101001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('101001', 3000.0, 0.0, 3000.0, 'TRY'),
            ('120000', 0.0, 1000.0, -1000.0, 'TRY'),
            ('120000', 0.0, 3000.0, -3000.0, 'TRY'),
        ])
        self.assertEqual(set(bordro.move_id.line_ids.partner_id.ids), {self.customer.id})
        self.assertEqual((first | second).mapped('state'), ['portfolio', 'portfolio'])
        self.assertEqual(first.partner_id, self.customer)
        self.assertEqual(first.carrying_balance, 1000.0)
        history = first.operation_ids
        self.assertEqual(len(history), 1)
        self.assertEqual((history.operation, history.state_from, history.state_to,
                          history.date, history.move_id),
                         ('receive', 'draft', 'portfolio', DAY1, bordro.move_id))

    def test_11_endorse(self):
        cheque = self.received()
        bordro = self.bordro('endorse', cheque, partner_id=self.supplier.id)
        self.assertEqual(self.lines(bordro.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('320000', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        payable = bordro.move_id.line_ids.filtered(lambda line: line.debit)
        self.assertEqual(payable.partner_id, self.supplier)
        self.assertEqual((cheque.state, cheque.holder_partner_id), ('endorsed', self.supplier))

    def test_12_collection_and_collateral(self):
        cheque = self.received()
        sent = self.bordro('send_collection', cheque, journal_id=self.bank.id)
        self.assertEqual(self.lines(sent.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('101002', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.bank_journal_id), ('collection', self.bank))
        back = self.bordro('withdraw', cheque)
        self.assertEqual(self.lines(back.move_id), [
            ('101001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('101002', 0.0, 1000.0, -1000.0, 'TRY'),
        ])
        self.assertEqual(cheque.state, 'portfolio')
        pledged = self.bordro('send_collateral', cheque, journal_id=self.bank.id)
        self.assertEqual(self.lines(pledged.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('101003', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual(cheque.state, 'collateral')

    def test_13_collect_at_bank_and_in_cash(self):
        cheque = self.received('C-1')
        self.bordro('send_collection', cheque, journal_id=self.bank.id)
        collected = self.bordro('collect_bank', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(collected.move_id), sorted([
            ('101002', 0.0, 1000.0, -1000.0, 'TRY'),
            (self.bank_code, 1000.0, 0.0, 1000.0, 'TRY'),
        ]))
        self.assertEqual(cheque.state, 'collected')
        self.assertEqual(cheque.carrying_balance, 0.0)
        other = self.received('C-2', 2500.0)
        cashed = self.bordro('collect_cash', other, journal_id=self.cash.id)
        self.assertEqual(self.lines(cashed.move_id), sorted([
            ('101001', 0.0, 2500.0, -2500.0, 'TRY'),
            (self.cash_code, 2500.0, 0.0, 2500.0, 'TRY'),
        ]))

    def test_14_unpaid_cheque_returned_to_customer(self):
        cheque = self.received()
        bounced = self.bordro('unpaid', cheque)
        self.assertEqual(self.lines(bounced.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('128001', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual(cheque.state, 'unpaid')
        returned = self.bordro('return_customer', cheque)
        self.assertEqual(self.lines(returned.move_id), [
            ('120000', 1000.0, 0.0, 1000.0, 'TRY'),
            ('128001', 0.0, 1000.0, -1000.0, 'TRY'),
        ])
        self.assertEqual(returned.move_id.line_ids.filtered(lambda line: line.debit).partner_id,
                         self.customer)
        self.assertEqual(cheque.state, 'returned')

    def test_15_endorsed_cheque_comes_back_unpaid(self):
        cheque = self.received()
        self.bordro('endorse', cheque, partner_id=self.supplier.id)
        bounced = self.bordro('unpaid', cheque)
        self.assertEqual(self.lines(bounced.move_id), [
            ('128001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('320000', 0.0, 1000.0, -1000.0, 'TRY'),
        ])
        self.assertEqual(bounced.move_id.line_ids.filtered(lambda line: line.credit).partner_id,
                         self.supplier)
        # collected later from the drawer in cash
        cashed = self.bordro('collect_cash', cheque, journal_id=self.cash.id)
        self.assertEqual(self.lines(cashed.move_id), sorted([
            ('128001', 0.0, 1000.0, -1000.0, 'TRY'),
            (self.cash_code, 1000.0, 0.0, 1000.0, 'TRY'),
        ]))

    def test_16_notes_received(self):
        note = self.doc('S-1', 750.0, date(2026, 6, 30), kind='note', payment_place='İzmir')
        received = self.bordro('receive', note, partner_id=self.customer.id)
        self.assertEqual(self.lines(received.move_id), [
            ('120000', 0.0, 750.0, -750.0, 'TRY'),
            ('121001', 750.0, 0.0, 750.0, 'TRY'),
        ])
        sent = self.bordro('send_collection', note, journal_id=self.bank.id)
        self.assertEqual(self.lines(sent.move_id), [
            ('121001', 0.0, 750.0, -750.0, 'TRY'),
            ('121002', 750.0, 0.0, 750.0, 'TRY'),
        ])
        protested = self.bordro('unpaid', note)
        self.assertEqual(self.lines(protested.move_id), [
            ('121002', 0.0, 750.0, -750.0, 'TRY'),
            ('128002', 750.0, 0.0, 750.0, 'TRY'),
        ])
        other = self.doc('S-2', 400.0, date(2026, 6, 30), kind='note')
        self.bordro('receive', other, partner_id=self.customer.id)
        pledged = self.bordro('send_collateral', other, journal_id=self.bank.id)
        self.assertEqual(self.lines(pledged.move_id), [
            ('121001', 0.0, 400.0, -400.0, 'TRY'),
            ('121003', 400.0, 0.0, 400.0, 'TRY'),
        ])

    def test_17_own_cheque_given_paid_returned(self):
        cheque = self.doc('OC-1', 5000.0, date(2026, 5, 15), direction='issued')
        given = self.bordro('give', cheque, partner_id=self.supplier.id)
        self.assertEqual(self.lines(given.move_id), [
            ('103000', 0.0, 5000.0, -5000.0, 'TRY'),
            ('320000', 5000.0, 0.0, 5000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.partner_id), ('given', self.supplier))
        paid = self.bordro('pay', cheque, day=DAY2, journal_id=self.bank.id)
        bank_out = self.bank.outbound_payment_method_line_ids.payment_account_id[:1] \
            or self.bank.default_account_id
        self.assertEqual(self.lines(paid.move_id), sorted([
            ('103000', 5000.0, 0.0, 5000.0, 'TRY'),
            (self.code(bank_out), 0.0, 5000.0, -5000.0, 'TRY'),
        ]))
        self.assertEqual(cheque.state, 'paid')
        other = self.doc('OC-2', 1200.0, date(2026, 5, 15), direction='issued')
        self.bordro('give', other, partner_id=self.supplier.id)
        back = self.bordro('return_issued', other)
        self.assertEqual(self.lines(back.move_id), [
            ('103000', 1200.0, 0.0, 1200.0, 'TRY'),
            ('320000', 0.0, 1200.0, -1200.0, 'TRY'),
        ])
        self.assertEqual(other.state, 'returned')

    def test_18_own_note_given_and_paid_in_cash(self):
        note = self.doc('ON-1', 800.0, date(2026, 7, 1), kind='note', direction='issued')
        given = self.bordro('give', note, partner_id=self.supplier.id)
        self.assertEqual(self.lines(given.move_id), [
            ('320000', 800.0, 0.0, 800.0, 'TRY'),
            ('321000', 0.0, 800.0, -800.0, 'TRY'),
        ])
        paid = self.bordro('pay', note, journal_id=self.cash.id)
        cash_out = self.cash.outbound_payment_method_line_ids.payment_account_id[:1] \
            or self.cash.default_account_id
        self.assertEqual(self.lines(paid.move_id), sorted([
            ('321000', 800.0, 0.0, 800.0, 'TRY'),
            (self.code(cash_out), 0.0, 800.0, -800.0, 'TRY'),
        ]))

    # -- refusals -------------------------------------------------------------------------------

    def test_20_refusals(self):
        cheque = self.received()
        self.bordro('endorse', cheque, partner_id=self.supplier.id)
        with self.assertRaisesRegex(UserError, 'Endorsed: the operation'):
            self.bordro('endorse', cheque, partner_id=self.supplier.id)
        collected = self.received('C-2')
        self.bordro('collect_cash', collected, journal_id=self.cash.id)
        with self.assertRaisesRegex(UserError, 'Collected: the operation'):
            self.bordro('return_customer', collected)
        draft = self.doc('C-3', 100.0, date(2026, 5, 4))
        with self.assertRaisesRegex(UserError, 'Draft: the operation'):
            self.bordro('send_collection', draft, journal_id=self.bank.id)
        issued = self.doc('OC-1', 100.0, date(2026, 5, 4), direction='issued')
        with self.assertRaisesRegex(UserError, r'does not apply to Cheque OC-1 \(Issued\)'):
            self.bordro('receive', issued, partner_id=self.customer.id)
        with self.assertRaisesRegex(UserError, 'needs a partner'):
            self.bordro('receive', draft)
        portfolio = self.received('C-4')
        with self.assertRaisesRegex(UserError, 'needs a journal of type: Cash'):
            self.bordro('collect_cash', portfolio, journal_id=self.bank.id)
        with self.assertRaisesRegex(UserError, 'needs a bank or cash journal'):
            self.bordro('collect_bank', portfolio)
        with self.assertRaisesRegex(UserError, 'Add the cheques or notes'):
            self.bordro('withdraw', self.env['complete.tr.cheque'])
        with self.assertRaisesRegex(UserError, 'names another partner'):
            self.bordro('receive', self.doc('C-5', 10.0, date(2026, 5, 4),
                                            partner_id=self.customer2.id),
                        partner_id=self.customer.id)
        with self.assertRaisesRegex(UserError, 'only while it is a draft'):
            portfolio.amount = 2000.0
        with self.assertRaisesRegex(UserError, 'Only a draft cheque or note'):
            portfolio.unlink()
        posted = portfolio.bordro_ids
        with self.assertRaisesRegex(UserError, 'Only a draft bordro'):
            posted.unlink()
        with self.assertRaisesRegex(UserError, 'already posted'):
            posted.action_tr_post()
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            self.doc('C-6', -5.0, date(2026, 5, 4))

    # -- bordro totals and average due date -----------------------------------------------------

    def test_30_totals_and_average_due_date(self):
        # (1000 x 30 + 3000 x 61) / 4000 = 53.25 days -> 53 days after 2 March: 24 April
        first = self.doc('C-1', 1000.0, date(2026, 4, 1))
        second = self.doc('C-2', 3000.0, date(2026, 5, 2))
        bordro = self.bordro('receive', first | second, partner_id=self.customer.id)
        self.assertEqual(bordro.average_days, 53)
        self.assertEqual(bordro.average_due_date, date(2026, 4, 24))
        self.assertEqual(bordro.document_count, 2)
        self.assertEqual(bordro.currency_id, self.try_currency)
        self.assertEqual(bordro.amount_total, 4000.0)
        # half a day rounds up: (500 x 10 + 500 x 11) / 1000 = 10.5 -> 11
        half = self.bordro('receive', self.doc('C-3', 500.0, date(2026, 3, 12))
                           | self.doc('C-4', 500.0, date(2026, 3, 13)),
                           partner_id=self.customer.id, post=False)
        self.assertEqual((half.average_days, half.average_due_date), (11, date(2026, 3, 13)))

    def test_31_totals_by_currency(self):
        usd = self.doc('U-1', 100.0, date(2026, 3, 12), currency=self.usd)
        lira = self.doc('C-1', 2000.0, date(2026, 4, 1))
        bordro = self.bordro('receive', usd | lira, partner_id=self.customer.id, post=False)
        totals = [(cur.name, total, count) for cur, total, count in bordro._tr_totals()]
        self.assertEqual(totals, [('TRY', 2000.0, 1), ('USD', 100.0, 1)])
        self.assertFalse(bordro.currency_id)
        self.assertIn(formatLang(self.env, 100.0, currency_obj=self.usd), bordro.totals_html)
        # weights in lira at 2 March (1 USD = 40 TRY): (4000 x 10 + 2000 x 30) / 6000 = 16.67
        self.assertEqual((bordro.average_days, bordro.average_due_date),
                         (17, date(2026, 3, 19)))
        bordro.action_tr_post()
        # the PDF report (rendered as HTML in tests, where wkhtmltopdf is not called)
        html = self.env['ir.actions.report'].sudo()._render_qweb_html(
            'complete_l10n_tr_cheques.tr_bordro_report', bordro.ids)[0].decode()
        self.assertIn(bordro.name, html)
        self.assertIn(format_date(self.env, date(2026, 3, 19)), html)
        self.assertIn('U-1', html)
        self.assertIn('C-1', html)

    # -- reversal -------------------------------------------------------------------------------

    def test_40_reverse_last_operation(self):
        first = self.doc('C-1', 1000.0, date(2026, 4, 1))
        second = self.doc('C-2', 3000.0, date(2026, 5, 2))
        received = self.bordro('receive', first | second, partner_id=self.customer.id)
        sent = self.bordro('send_collection', first, day=DAY2, journal_id=self.bank.id)
        with self.assertRaisesRegex(UserError, 'had a later operation'):
            received.action_tr_reverse()
        first.action_tr_reverse_last()
        self.assertEqual(sent.state, 'reversed')
        self.assertEqual((first.state, first.bank_journal_id.id, first.carrying_balance),
                         ('portfolio', False, 1000.0))
        reversal = sent.reversal_move_id
        self.assertEqual(reversal.state, 'posted')
        self.assertEqual(reversal.date, DAY2)
        self.assertEqual(reversal.reversed_entry_id, sent.move_id)
        self.assertEqual(self.lines(reversal), [
            ('101001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('101002', 0.0, 1000.0, -1000.0, 'TRY'),
        ])
        self.assertTrue(first.operation_ids.filtered(lambda op: op.bordro_id == sent).reversed)
        with self.assertRaisesRegex(UserError, 'Only a posted bordro'):
            sent.action_tr_reverse()
        # now the receiving bordro is the last of both documents
        received.action_tr_reverse()
        self.assertEqual((first | second).mapped('state'), ['draft', 'draft'])
        self.assertEqual(self.lines(received.reversal_move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('101001', 0.0, 3000.0, -3000.0, 'TRY'),
            ('120000', 1000.0, 0.0, 1000.0, 'TRY'),
            ('120000', 3000.0, 0.0, 3000.0, 'TRY'),
        ])
        self.assertFalse(first.partner_id)
        # received again after the reversal
        again = self.bordro('receive', first, partner_id=self.customer.id)
        self.assertEqual(first.state, 'portfolio')
        self.assertEqual(first._tr_last_operation().bordro_id, again)
        with self.assertRaisesRegex(UserError, 'no operation to reverse'):
            self.doc('C-9', 1.0, date(2026, 5, 4)).action_tr_reverse_last()

    # -- foreign currency -----------------------------------------------------------------------

    def test_50_usd_cheque(self):
        cheque = self.doc('U-1', 1000.0, date(2026, 6, 1), currency=self.usd)
        received = self.bordro('receive', cheque, partner_id=self.customer.id)
        self.assertEqual(self.lines(received.move_id), [
            ('101001', 40000.0, 0.0, 1000.0, 'USD'),
            ('120000', 0.0, 40000.0, -1000.0, 'USD'),
        ])
        self.assertEqual(cheque.carrying_balance, 40000.0)
        # a move between two state accounts keeps the carrying value
        sent = self.bordro('send_collection', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(sent.move_id), [
            ('101001', 0.0, 40000.0, -1000.0, 'USD'),
            ('101002', 40000.0, 0.0, 1000.0, 'USD'),
        ])
        # collected at 50: the bank at the day's rate, the difference a gain on 646
        collected = self.bordro('collect_bank', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(collected.move_id), sorted([
            ('101002', 0.0, 40000.0, -1000.0, 'USD'),
            (self.bank_code, 50000.0, 0.0, 1000.0, 'USD'),
            ('646000', 0.0, 10000.0, -10000.0, 'TRY'),
        ]))
        # reversing the collection puts the cheque back at its carrying value
        collected.action_tr_reverse()
        self.assertEqual((cheque.state, cheque.carrying_balance), ('collection', 40000.0))

    def test_51_usd_own_cheque_paid_at_a_higher_rate(self):
        cheque = self.doc('OU-1', 200.0, date(2026, 6, 1), currency=self.usd,
                          direction='issued')
        self.bordro('give', cheque, partner_id=self.supplier.id)
        paid = self.bordro('pay', cheque, day=DAY2, journal_id=self.bank.id)
        bank_out = self.bank.outbound_payment_method_line_ids.payment_account_id[:1] \
            or self.bank.default_account_id
        self.assertEqual(self.lines(paid.move_id), sorted([
            ('103000', 8000.0, 0.0, 200.0, 'USD'),
            (self.code(bank_out), 0.0, 10000.0, -200.0, 'USD'),
            ('656000', 2000.0, 0.0, 2000.0, 'TRY'),
        ]))

    # -- companies ------------------------------------------------------------------------------

    def test_60_companies_kept_apart(self):
        mine = self.received('C-1')
        other = self.env['complete.tr.cheque'].sudo().create({
            'name': 'B-1', 'amount': 500.0, 'due_date': date(2026, 5, 4),
            'company_id': self.company_b.id, 'currency_id': self.try_currency.id})
        other_bordro = self.env['complete.tr.cheque.bordro'].sudo().create({
            'operation': 'withdraw', 'company_id': self.company_b.id})
        Document = self.env['complete.tr.cheque']
        self.assertEqual(Document.search([('name', 'in', ('C-1', 'B-1'))]), mine)
        self.assertNotIn(other_bordro, self.env['complete.tr.cheque.bordro'].search([]))
        with self.assertRaises(AccessError):
            other.with_user(self.user).read(['name'])
        with self.assertRaises(AccessError):
            other_bordro.with_user(self.user).read(['name'])
        # each company has its own accounts
        portfolio_b = self.company_b.sudo().tr_chq_portfolio_account_id
        self.assertNotEqual(self.company.tr_chq_portfolio_account_id, portfolio_b)
        self.assertEqual(portfolio_b.with_company(self.company_b).code, '101001')
        self.assertEqual(portfolio_b.company_ids, self.company_b)
        # a bordro of one company does not take the document of another
        with self.assertRaises((UserError, ValidationError)):
            bordro = self.env['complete.tr.cheque.bordro'].sudo().create({
                'operation': 'receive', 'date': DAY1, 'company_id': self.company.id,
                'partner_id': self.customer.id, 'document_ids': [Command.set(other.ids)]})
            bordro.action_tr_post()
        self.assertEqual(other.sudo().state, 'draft')
