# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The cheque and note portfolio on a TRY company with the Community chart ``tr``."""
import re
from datetime import date

from lxml import etree
from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import format_date, formatLang, mute_logger
from psycopg2 import IntegrityError

DAY1 = date(2026, 3, 2)
DAY2 = date(2026, 4, 1)
DUE = date(2026, 5, 4)
STATE_FIELDS = (
    'tr_chq_portfolio_account_id', 'tr_chq_collection_account_id',
    'tr_chq_collateral_account_id', 'tr_chq_unpaid_account_id',
    'tr_note_portfolio_account_id', 'tr_note_collection_account_id',
    'tr_note_collateral_account_id', 'tr_note_unpaid_account_id',
    'tr_chq_issued_account_id', 'tr_note_issued_account_id')
DEFAULT_CODES = ['101001', '101002', '101003', '128001', '121001', '121002', '121003',
                 '128002', '103000', '321000']


@tagged('post_install', '-at_install')
class TestTrChequePortfolio(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.try_currency = cls.env.ref('base.TRY')
        cls.usd = cls.env.ref('base.USD')
        (cls.try_currency | cls.usd).active = True
        # both companies load the chart after the module is installed
        cls.company = cls._tr_company('Portföy Deneme A.Ş.')
        cls.company_b = cls._tr_company('Başka Firma A.Ş.')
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
        # a bank and a cash register with accounts of our own, so the expected codes are known
        Account = cls.env['account.account'].with_company(cls.company)
        cls.bank_account = Account.create({'code': '102010', 'name': 'Test Bankası',
                                           'account_type': 'asset_cash'})
        cls.cash_account = Account.create({'code': '100010', 'name': 'Merkez Kasa',
                                           'account_type': 'asset_cash'})
        cls.outstanding = Account.create({'code': '102990', 'name': 'Bekleyen Tahsilatlar',
                                          'account_type': 'asset_current', 'reconcile': True})
        Journal = cls.env['account.journal']
        cls.bank = Journal.create({'name': 'Test Bankası', 'code': 'TBK', 'type': 'bank',
                                   'company_id': cls.company.id,
                                   'default_account_id': cls.bank_account.id})
        cls.cash = Journal.create({'name': 'Merkez Kasa', 'code': 'TKS', 'type': 'cash',
                                   'company_id': cls.company.id,
                                   'default_account_id': cls.cash_account.id})
        cls.user = cls._user('tr_cheque_billing', 'account.group_account_invoice')
        cls.accountant = cls._user('tr_cheque_accountant', 'account.group_account_user')
        cls.reader = cls._user('tr_cheque_reader', 'account.group_account_readonly')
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

    @classmethod
    def _user(cls, login, group):
        return new_test_user(
            cls.env, login=login, groups=f'base.group_user,{group}', lang='en_US',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])

    # -- helpers --------------------------------------------------------------------------------

    def doc(self, number, amount, due=DUE, kind='cheque', direction='received', currency=None,
            **values):
        values.setdefault('bank_name', 'Ziraat')
        return self.env['complete.tr.cheque'].create({
            'name': number, 'amount': amount, 'due_date': due, 'kind': kind,
            'direction': direction, 'company_id': self.company.id,
            'currency_id': (currency or self.try_currency).id, **values})

    def bordro(self, operation, documents, day=DAY1, post=True, **values):
        bordro = self.env['complete.tr.cheque.bordro'].create({
            'operation': operation, 'date': day, 'company_id': self.company.id,
            'document_ids': [Command.set(documents.ids)], **values})
        if post:
            bordro.action_tr_post()
        return bordro

    def reverse(self, bordro, day=None):
        wizard = self.env['complete.tr.cheque.reversal'].with_user(self.accountant).create(
            {'bordro_id': bordro.id, 'date': day or bordro.date})
        wizard.action_tr_confirm()

    def lines(self, move):
        """(code, debit, credit, amount in currency, currency) of each line, sorted, read from
        the database."""
        self.env.flush_all()
        self.env.invalidate_all()
        return sorted(
            (line.account_id.with_company(move.company_id).code, line.debit, line.credit,
             line.amount_currency, line.currency_id.name)
            for line in move.line_ids)

    def report_text(self, bordro):
        """The printed bordro (its HTML, as wkhtmltopdf is not called in tests) as plain
        text with the spaces collapsed."""
        html = self.env['ir.actions.report'].sudo()._render_qweb_html(
            'complete_l10n_tr_cheques.tr_bordro_report', bordro.ids)[0].decode()
        text = re.sub(r'<[^>]+>', ' ', html).replace('&nbsp;', ' ').replace('\xa0', ' ')
        return ' '.join(text.split()).replace('( ', '(').replace(' )', ')')

    def code(self, account, company=None):
        return account.with_company(company or self.company).code

    def received(self, number='C-1', amount=1000.0, due=DUE, day=DAY1, **values):
        document = self.doc(number, amount, due, **values)
        self.bordro('receive', document, day=day, partner_id=self.customer.id)
        return document

    # -- settings -------------------------------------------------------------------------------

    def test_01_default_accounts(self):
        company = self.company
        self.assertEqual([self.code(company[f]) for f in STATE_FIELDS], DEFAULT_CODES)
        self.assertEqual((company.tr_chq_journal_id.code, company.tr_chq_journal_id.type),
                         ('CSI', 'general'))
        self.assertTrue(company.tr_chq_bank_direct)
        self.assertEqual(self.code(company.tr_chq_portfolio_account_id.parent_id),
                         self.code(self.env['account.chart.template'].with_company(company)
                                   .ref('tr101').parent_id))
        # a second run creates nothing new
        before = self.env['account.account'].sudo().search_count([])
        company.sudo()._tr_chq_setup()
        self.assertEqual(self.env['account.account'].sudo().search_count([]), before)

    def test_02_defaults_on_a_second_company(self):
        company_b = self.company_b.sudo()
        self.assertEqual([self.code(company_b[f], company_b) for f in STATE_FIELDS],
                         DEFAULT_CODES)
        self.assertEqual(company_b.tr_chq_journal_id.company_id, company_b)
        self.assertEqual(company_b.tr_chq_journal_id.code, 'CSI')
        for fname in STATE_FIELDS[:8]:
            self.assertEqual(company_b[fname].company_ids, company_b, fname)
            self.assertNotEqual(company_b[fname], self.company[fname], fname)

    def test_03_existing_codes_adopted_with_care(self):
        company_b = self.company_b.sudo()
        portfolio = company_b.tr_chq_portfolio_account_id
        collection = company_b.tr_chq_collection_account_id
        journal = company_b.tr_chq_journal_id
        company_b.write({'tr_chq_portfolio_account_id': False,
                         'tr_chq_collection_account_id': False, 'tr_chq_journal_id': False})
        portfolio.active = False
        collection.account_type = 'expense'
        journal.code = 'CSX'
        self.env.flush_all()
        income = self.env['account.chart.template'].sudo().with_company(company_b).ref('tr600')
        self.env['account.journal'].sudo().create({
            'name': 'Satış CSI', 'code': 'CSI', 'type': 'sale', 'company_id': company_b.id,
            'default_account_id': income.id})
        with mute_logger('odoo.addons.complete_l10n_tr_cheques.models.res_company'):
            company_b._tr_chq_setup()
        # the archived account of the right type is reactivated
        self.assertEqual(company_b.tr_chq_portfolio_account_id, portfolio)
        self.assertTrue(portfolio.active)
        # the account of another type is not adopted
        self.assertFalse(company_b.tr_chq_collection_account_id)
        # the journal code taken by a sales journal: a general journal CSI2
        self.assertEqual((company_b.tr_chq_journal_id.code, company_b.tr_chq_journal_id.type),
                         ('CSI2', 'general'))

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
        # back in the portfolio, the cheque is at no bank any more; the reversal restores it
        self.assertEqual((cheque.state, cheque.bank_journal_id.id, cheque.carrying_balance),
                         ('portfolio', False, 1000.0))
        self.reverse(back)
        self.assertEqual((cheque.state, cheque.bank_journal_id), ('collection', self.bank))
        back = self.bordro('withdraw', cheque)
        self.assertFalse(cheque.bank_journal_id)
        pledged = self.bordro('send_collateral', cheque, journal_id=self.bank.id)
        self.assertEqual(self.lines(pledged.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('101003', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.bank_journal_id, cheque.carrying_balance),
                         ('collateral', self.bank, 1000.0))

    def test_13_collect_at_bank_and_in_cash(self):
        cheque = self.received('C-1')
        self.bordro('send_collection', cheque, journal_id=self.bank.id)
        collected = self.bordro('collect_bank', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(collected.move_id), [
            ('101002', 0.0, 1000.0, -1000.0, 'TRY'),
            ('102010', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual(cheque.state, 'collected')
        self.assertEqual(cheque.carrying_balance, 0.0)
        other = self.received('C-2', 2500.0)
        cashed = self.bordro('collect_cash', other, journal_id=self.cash.id)
        self.assertEqual(self.lines(cashed.move_id), [
            ('100010', 2500.0, 0.0, 2500.0, 'TRY'),
            ('101001', 0.0, 2500.0, -2500.0, 'TRY'),
        ])
        self.assertEqual((other.state, other.carrying_balance, other.bank_journal_id),
                         ('collected', 0.0, self.cash))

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
        self.assertEqual((cheque.state, cheque.carrying_balance), ('returned', 0.0))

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
        # leaving the endorsed state clears the endorsee; the reversal restores it
        self.assertFalse(cheque.holder_partner_id)
        self.reverse(bounced)
        self.assertEqual((cheque.state, cheque.holder_partner_id), ('endorsed', self.supplier))
        self.bordro('unpaid', cheque)
        cashed = self.bordro('collect_cash', cheque, journal_id=self.cash.id)
        self.assertEqual(self.lines(cashed.move_id), [
            ('100010', 1000.0, 0.0, 1000.0, 'TRY'),
            ('128001', 0.0, 1000.0, -1000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('collected', 0.0))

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
        self.assertEqual((note.state, note.carrying_balance), ('unpaid', 750.0))
        self.assertEqual((other.state, other.carrying_balance), ('collateral', 400.0))

    def test_17_note_withdrawn_endorsed_and_collected(self):
        note = self.doc('S-1', 600.0, kind='note')
        self.bordro('receive', note, partner_id=self.customer.id)
        self.bordro('send_collateral', note, journal_id=self.bank.id)
        withdrawn = self.bordro('withdraw', note)
        self.assertEqual(self.lines(withdrawn.move_id), [
            ('121001', 600.0, 0.0, 600.0, 'TRY'),
            ('121003', 0.0, 600.0, -600.0, 'TRY'),
        ])
        endorsed = self.bordro('endorse', note, partner_id=self.supplier.id)
        self.assertEqual(self.lines(endorsed.move_id), [
            ('121001', 0.0, 600.0, -600.0, 'TRY'),
            ('320000', 600.0, 0.0, 600.0, 'TRY'),
        ])
        other = self.doc('S-2', 900.0, kind='note')
        self.bordro('receive', other, partner_id=self.customer.id)
        collected = self.bordro('collect_bank', other, journal_id=self.bank.id)
        self.assertEqual(self.lines(collected.move_id), [
            ('102010', 900.0, 0.0, 900.0, 'TRY'),
            ('121001', 0.0, 900.0, -900.0, 'TRY'),
        ])
        self.assertEqual((note.state, note.carrying_balance, note.holder_partner_id),
                         ('endorsed', 0.0, self.supplier))
        self.assertEqual((other.state, other.carrying_balance), ('collected', 0.0))

    def test_18_own_cheque_given_paid_returned(self):
        cheque = self.doc('OC-1', 5000.0, date(2026, 5, 15), direction='issued')
        given = self.bordro('give', cheque, partner_id=self.supplier.id)
        self.assertEqual(self.lines(given.move_id), [
            ('103000', 0.0, 5000.0, -5000.0, 'TRY'),
            ('320000', 5000.0, 0.0, 5000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.partner_id), ('given', self.supplier))
        paid = self.bordro('pay', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(paid.move_id), [
            ('102010', 0.0, 5000.0, -5000.0, 'TRY'),
            ('103000', 5000.0, 0.0, 5000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance, cheque.bank_journal_id),
                         ('paid', 0.0, self.bank))
        other = self.doc('OC-2', 1200.0, date(2026, 5, 15), direction='issued')
        self.bordro('give', other, partner_id=self.supplier.id)
        back = self.bordro('return_issued', other)
        self.assertEqual(self.lines(back.move_id), [
            ('103000', 1200.0, 0.0, 1200.0, 'TRY'),
            ('320000', 0.0, 1200.0, -1200.0, 'TRY'),
        ])
        self.assertEqual((other.state, other.carrying_balance), ('returned', 0.0))

    def test_19_own_note_given_and_paid_in_cash(self):
        note = self.doc('ON-1', 800.0, date(2026, 7, 1), kind='note', direction='issued')
        given = self.bordro('give', note, partner_id=self.supplier.id)
        self.assertEqual(self.lines(given.move_id), [
            ('320000', 800.0, 0.0, 800.0, 'TRY'),
            ('321000', 0.0, 800.0, -800.0, 'TRY'),
        ])
        paid = self.bordro('pay', note, journal_id=self.cash.id)
        self.assertEqual(self.lines(paid.move_id), [
            ('100010', 0.0, 800.0, -800.0, 'TRY'),
            ('321000', 800.0, 0.0, 800.0, 'TRY'),
        ])
        self.assertEqual((note.state, note.carrying_balance), ('paid', 0.0))

    def test_1a_collateral_collected_and_unpaid_portfolio_returned(self):
        collected = self.received('C-1')
        self.bordro('send_collateral', collected, journal_id=self.bank.id)
        at_bank = self.bordro('collect_bank', collected, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(at_bank.move_id), [
            ('101003', 0.0, 1000.0, -1000.0, 'TRY'),
            ('102010', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual((collected.state, collected.carrying_balance), ('collected', 0.0))
        bounced = self.received('C-2', 700.0)
        self.bordro('send_collateral', bounced, journal_id=self.bank.id)
        unpaid = self.bordro('unpaid', bounced, day=DAY2)
        self.assertEqual(self.lines(unpaid.move_id), [
            ('101003', 0.0, 700.0, -700.0, 'TRY'),
            ('128001', 700.0, 0.0, 700.0, 'TRY'),
        ])
        self.assertEqual((bounced.state, bounced.carrying_balance), ('unpaid', 700.0))
        kept = self.received('C-3', 300.0)
        returned = self.bordro('return_customer', kept, partner_id=self.customer.id)
        self.assertEqual(self.lines(returned.move_id), [
            ('101001', 0.0, 300.0, -300.0, 'TRY'),
            ('120000', 300.0, 0.0, 300.0, 'TRY'),
        ])
        self.assertEqual(returned.move_id.line_ids.filtered(lambda line: line.debit).partner_id,
                         self.customer)
        self.assertEqual((kept.state, kept.carrying_balance), ('returned', 0.0))

    def test_1b_returns_refuse_another_partner(self):
        cheque = self.received()
        with self.assertRaisesRegex(UserError, 'names another partner'):
            self.bordro('return_customer', cheque, partner_id=self.customer2.id)
        self.assertEqual(cheque.state, 'portfolio')
        own = self.doc('OC-1', 500.0, direction='issued')
        self.bordro('give', own, partner_id=self.supplier.id)
        with self.assertRaisesRegex(UserError, 'names another partner'):
            self.bordro('return_issued', own, partner_id=self.customer.id)
        self.assertEqual(own.state, 'given')
        back = self.bordro('return_issued', own, partner_id=self.supplier.id)
        self.assertEqual(self.lines(back.move_id), [
            ('103000', 500.0, 0.0, 500.0, 'TRY'),
            ('320000', 0.0, 500.0, -500.0, 'TRY'),
        ])
        self.assertEqual((own.state, own.carrying_balance), ('returned', 0.0))

    def test_1c_return_bordro_of_two_partners(self):
        first = self.received('C-1', 1000.0)
        second = self.doc('C-2', 2000.0)
        self.bordro('receive', second, partner_id=self.customer2.id)
        # a partner set on the bordro: the other partner's document is refused
        with self.assertRaisesRegex(
                UserError, r'Cheque C-2 names another partner \(İkinci Alıcı Ltd\.\)'):
            self.bordro('return_customer', first | second, partner_id=self.customer.id)
        self.assertEqual((first | second).mapped('state'), ['portfolio', 'portfolio'])
        # no partner: each document goes back to its own customer
        returned = self.bordro('return_customer', first | second)
        self.env.flush_all()
        self.assertEqual(sorted(
            (self.code(line.account_id), line.debit, line.credit, line.amount_currency,
             line.partner_id.name) for line in returned.move_id.line_ids), [
            ('101001', 0.0, 1000.0, -1000.0, 'Alıcı Ltd.'),
            ('101001', 0.0, 2000.0, -2000.0, 'İkinci Alıcı Ltd.'),
            ('120000', 1000.0, 0.0, 1000.0, 'Alıcı Ltd.'),
            ('120000', 2000.0, 0.0, 2000.0, 'İkinci Alıcı Ltd.'),
        ])
        self.assertEqual([(d.state, d.carrying_balance) for d in first | second],
                         [('returned', 0.0), ('returned', 0.0)])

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
        draft = self.doc('C-3', 100.0)
        with self.assertRaisesRegex(UserError, 'Draft: the operation'):
            self.bordro('send_collection', draft, journal_id=self.bank.id)
        issued = self.doc('OC-1', 100.0, direction='issued')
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
            self.bordro('receive', self.doc('C-5', 10.0, partner_id=self.customer2.id),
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
            self.doc('C-6', -5.0)

    def test_21_no_back_dated_operation(self):
        cheque = self.received(day=date(2026, 3, 10))
        with self.assertRaisesRegex(UserError, 'cannot be earlier'):
            self.bordro('endorse', cheque, day=date(2026, 3, 5), partner_id=self.supplier.id)
        self.assertEqual(cheque.state, 'portfolio')
        # the same day is allowed, and the last operation is the last one created
        same_day = self.bordro('endorse', cheque, day=date(2026, 3, 10),
                               partner_id=self.supplier.id)
        self.assertEqual(cheque._tr_last_operation().bordro_id, same_day)
        with self.assertRaisesRegex(UserError, 'had a later operation'):
            self.reverse(cheque.operation_ids.sorted('id')[0].bordro_id)

    def test_22_foreign_currency_needs_a_rate(self):
        cheque = self.doc('U-1', 100.0, currency=self.usd)
        with self.assertRaisesRegex(UserError, 'USD has no rate for Portföy Deneme'):
            self.bordro('receive', cheque, day=date(2026, 2, 20), partner_id=self.customer.id)
        self.assertEqual(cheque.state, 'draft')

    def test_22b_only_a_same_day_rate(self):
        # only a rate dated on the bordro's date: with no earlier rate the Community converts
        # at its earliest rate, the same-day one, not at 1.0
        eur = self.env.ref('base.EUR')
        eur.sudo().active = True
        self.env['res.currency.rate'].sudo().search([('currency_id', '=', eur.id)]).unlink()
        self.env['res.currency.rate'].sudo().create({
            'name': DAY1, 'rate': 0.025, 'currency_id': eur.id, 'company_id': self.company.id})
        cheque = self.doc('E-1', 1000.0, currency=eur)
        received = self.bordro('receive', cheque, partner_id=self.customer.id)
        self.assertEqual(self.lines(received.move_id), [
            ('101001', 40000.0, 0.0, 1000.0, 'EUR'),
            ('120000', 0.0, 40000.0, -1000.0, 'EUR'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('portfolio', 40000.0))

    def test_23_billing_user_cannot_forge_the_portfolio(self):
        cheque = self.received()
        with self.assertRaisesRegex(UserError, 'set by its operations only'):
            cheque.write({'state': 'collected'})
        with self.assertRaisesRegex(UserError, 'set by its operations only'):
            cheque.write({'carrying_balance': 1.0})
        with self.assertRaisesRegex(UserError, 'set by its operations only'):
            self.doc('C-2', 10.0, state='portfolio')
        with self.assertRaises(AccessError):
            cheque.operation_ids.write({'reversed': True})
        with self.assertRaises(AccessError):
            self.env['complete.tr.cheque.operation'].create({
                'document_id': cheque.id, 'bordro_id': cheque.bordro_ids.id, 'date': DAY1,
                'operation': 'withdraw'})
        with self.assertRaisesRegex(UserError, 'only while it is a draft'):
            cheque.write({'partner_id': self.customer2.id})
        with self.assertRaisesRegex(UserError, 'only while it is a draft'):
            cheque.write({'due_date': date(2026, 9, 1)})
        cheque.write({'note': 'kept in the safe'})
        bordro = cheque.bordro_ids
        with self.assertRaisesRegex(UserError, 'set by posting'):
            bordro.write({'state': 'draft'})
        with self.assertRaisesRegex(UserError, 'cannot be changed'):
            bordro.write({'date': DAY2})
        # the remark of a posted bordro stays editable: it is not part of the entry
        bordro.write({'note': 'handed over at the counter'})
        self.assertEqual(bordro.note, 'handed over at the counter')
        self.assertEqual((cheque.state, cheque.carrying_balance), ('portfolio', 1000.0))

    def test_24_reader_cannot_post_billing_cannot_reverse(self):
        draft = self.bordro('receive', self.doc('C-1', 100.0), partner_id=self.customer.id,
                            post=False)
        with self.assertRaises(AccessError):
            draft.with_user(self.reader).action_tr_post()
        self.assertEqual(draft.state, 'draft')
        draft.action_tr_post()
        with self.assertRaises(AccessError):
            draft.action_tr_reverse()
        with self.assertRaises(AccessError):
            draft._tr_reverse()
        self.assertEqual(draft.state, 'posted')

    def test_25_received_document_is_unique(self):
        self.doc('C-1', 100.0, bank_branch='Konak', bank_account_number='123')
        with self.assertRaisesRegex(ValidationError, 'already recorded'):
            self.doc('C-1', 200.0, bank_branch='Konak', bank_account_number='123')
        # another branch, or our own cheques, are not the same document
        self.doc('C-1', 200.0, bank_branch='Alsancak', bank_account_number='123')
        self.doc('C-1', 100.0, direction='issued')
        self.doc('C-1', 100.0, direction='issued')
        # each part of the rule: the kind, the bank, the account number, the company
        self.doc('C-1', 100.0, kind='note', bank_branch='Konak', bank_account_number='123')
        self.doc('C-1', 100.0, bank_name='Garanti', bank_branch='Konak',
                 bank_account_number='123')
        self.doc('C-1', 100.0, bank_branch='Konak', bank_account_number='456')
        self.env['complete.tr.cheque'].sudo().create({
            'name': 'C-1', 'amount': 100.0, 'due_date': DUE, 'bank_name': 'Ziraat',
            'bank_branch': 'Konak', 'bank_account_number': '123',
            'company_id': self.company_b.id, 'currency_id': self.try_currency.id})
        with self.assertRaisesRegex(ValidationError, 'already recorded'):
            self.doc('C-1', 100.0, kind='note', bank_branch='Konak', bank_account_number='123')

    def test_26_through_the_outstanding_account(self):
        self.company.sudo().tr_chq_bank_direct = False
        methods = self.bank.sudo().inbound_payment_method_line_ids
        if not methods:
            methods = self.env['account.payment.method.line'].sudo().create({
                'journal_id': self.bank.id,
                'payment_method_id': self.env.ref('account.account_payment_method_manual_in').id,
            })
        methods[:1].payment_account_id = self.outstanding
        cheque = self.received()
        collected = self.bordro('collect_bank', cheque, journal_id=self.bank.id)
        self.assertEqual(self.lines(collected.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('102990', 1000.0, 0.0, 1000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('collected', 0.0))

    def test_27_paid_through_the_outstanding_account(self):
        self.company.sudo().tr_chq_bank_direct = False
        outstanding = self.env['account.account'].sudo().with_company(self.company).create({
            'code': '102991', 'name': 'Bekleyen Ödemeler', 'account_type': 'asset_current',
            'reconcile': True})
        methods = self.bank.sudo().outbound_payment_method_line_ids
        if not methods:
            methods = self.env['account.payment.method.line'].sudo().create({
                'journal_id': self.bank.id,
                'payment_method_id': self.env.ref('account.account_payment_method_manual_out').id,
            })
        methods[:1].payment_account_id = outstanding
        cheque = self.doc('OC-1', 5000.0, direction='issued')
        self.bordro('give', cheque, partner_id=self.supplier.id)
        paid = self.bordro('pay', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(paid.move_id), [
            ('102991', 0.0, 5000.0, -5000.0, 'TRY'),
            ('103000', 5000.0, 0.0, 5000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('paid', 0.0))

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
        self.assertIn('Total (2 documents) 4,000.00', self.report_text(bordro))

    def test_30b_due_dates_before_the_bordro_date(self):
        # (1000 x -10 + 3000 x 10) / 4000 = 5 days after 2 March: 7 March
        mixed = self.bordro('receive', self.doc('C-1', 1000.0, date(2026, 2, 20))
                            | self.doc('C-2', 3000.0, date(2026, 3, 12)),
                            partner_id=self.customer.id, post=False)
        self.assertEqual((mixed.average_days, mixed.average_due_date), (5, date(2026, 3, 7)))
        # (1000 x -5 + 1000 x -6) / 2000 = -5.5: half a day rounds away from the bordro date,
        # to -6 days, 24 February
        before = self.bordro('receive', self.doc('C-3', 1000.0, date(2026, 2, 25))
                             | self.doc('C-4', 1000.0, date(2026, 2, 24)),
                             partner_id=self.customer.id, post=False)
        self.assertEqual((before.average_days, before.average_due_date),
                         (-6, date(2026, 2, 24)))
        before.action_tr_post()
        self.assertEqual(before.average_due_date, date(2026, 2, 24))

    def test_31_mixed_currency_bordro(self):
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
        self.assertEqual(self.lines(bordro.move_id), [
            ('101001', 2000.0, 0.0, 2000.0, 'TRY'),
            ('101001', 4000.0, 0.0, 100.0, 'USD'),
            ('120000', 0.0, 2000.0, -2000.0, 'TRY'),
            ('120000', 0.0, 4000.0, -100.0, 'USD'),
        ])
        # the PDF report (rendered as HTML in tests, where wkhtmltopdf is not called)
        html = self.env['ir.actions.report'].sudo()._render_qweb_html(
            'complete_l10n_tr_cheques.tr_bordro_report', bordro.ids)[0].decode()
        self.assertIn(bordro.name, html)
        self.assertIn(format_date(self.env, date(2026, 3, 19)), html)
        self.assertIn('U-1', html)
        self.assertIn('C-1', html)
        # one total row per currency, sorted by currency
        self.assertRegex(self.report_text(bordro),
                         r'Total \(1 documents\) [^0-9]*2,000\.00[^0-9]*'
                         r'Total \(1 documents\) [^0-9]*100\.00')

    def test_32_cheques_and_notes_in_one_bordro(self):
        cheque = self.doc('C-1', 1000.0)
        note = self.doc('S-1', 500.0, kind='note')
        received = self.bordro('receive', cheque | note, partner_id=self.customer.id)
        self.assertEqual(self.lines(received.move_id), [
            ('101001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('120000', 0.0, 500.0, -500.0, 'TRY'),
            ('120000', 0.0, 1000.0, -1000.0, 'TRY'),
            ('121001', 500.0, 0.0, 500.0, 'TRY'),
        ])
        sent = self.bordro('send_collection', cheque | note, journal_id=self.bank.id)
        self.assertEqual(self.lines(sent.move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('101002', 1000.0, 0.0, 1000.0, 'TRY'),
            ('121001', 0.0, 500.0, -500.0, 'TRY'),
            ('121002', 500.0, 0.0, 500.0, 'TRY'),
        ])
        self.assertEqual([(d.state, d.carrying_balance) for d in cheque | note],
                         [('collection', 1000.0), ('collection', 500.0)])

    # -- reversal -------------------------------------------------------------------------------

    def test_40_reverse_last_operation(self):
        first = self.doc('C-1', 1000.0, date(2026, 4, 1))
        second = self.doc('C-2', 3000.0, date(2026, 5, 2))
        received = self.bordro('receive', first | second, partner_id=self.customer.id)
        sent = self.bordro('send_collection', first, day=DAY2, journal_id=self.bank.id)
        with self.assertRaisesRegex(UserError, 'had a later operation'):
            self.reverse(received)
        action = first.with_user(self.accountant).action_tr_reverse_last()
        self.assertEqual((action['res_model'], action['context']['default_bordro_id'],
                          action['context']['default_date']),
                         ('complete.tr.cheque.reversal', sent.id, DAY2))
        with self.assertRaisesRegex(UserError, 'cannot be dated before'):
            self.reverse(sent, date(2026, 3, 31))
        self.reverse(sent, date(2026, 4, 3))
        self.assertEqual(sent.state, 'reversed')
        self.assertEqual((first.state, first.bank_journal_id.id, first.carrying_balance),
                         ('portfolio', False, 1000.0))
        reversal = sent.reversal_move_id
        self.assertEqual(reversal.state, 'posted')
        self.assertEqual(reversal.date, date(2026, 4, 3))
        self.assertEqual(reversal.reversed_entry_id, sent.move_id)
        self.assertEqual(self.lines(reversal), [
            ('101001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('101002', 0.0, 1000.0, -1000.0, 'TRY'),
        ])
        self.assertTrue(first.operation_ids.filtered(lambda op: op.bordro_id == sent).reversed)
        with self.assertRaisesRegex(UserError, 'Only a posted bordro'):
            self.reverse(sent)
        # now the receiving bordro is the last of both documents
        self.reverse(received)
        self.assertEqual((first | second).mapped('state'), ['draft', 'draft'])
        self.assertEqual(self.lines(received.reversal_move_id), [
            ('101001', 0.0, 1000.0, -1000.0, 'TRY'),
            ('101001', 0.0, 3000.0, -3000.0, 'TRY'),
            ('120000', 1000.0, 0.0, 1000.0, 'TRY'),
            ('120000', 3000.0, 0.0, 3000.0, 'TRY'),
        ])
        self.assertFalse(first.partner_id)
        # a draft again: it can be corrected and received again
        first.amount = 1100.0
        again = self.bordro('receive', first, day=DAY2, partner_id=self.customer.id)
        self.assertEqual(self.lines(again.move_id), [
            ('101001', 1100.0, 0.0, 1100.0, 'TRY'),
            ('120000', 0.0, 1100.0, -1100.0, 'TRY'),
        ])
        self.assertEqual((first.state, first.carrying_balance), ('portfolio', 1100.0))
        self.assertEqual(first._tr_last_operation().bordro_id, again)
        with self.assertRaisesRegex(UserError, 'no operation to reverse'):
            self.doc('C-9', 1.0).action_tr_reverse_last()

    def test_41_reverse_an_endorsement(self):
        cheque = self.received()
        endorsed = self.bordro('endorse', cheque, partner_id=self.supplier.id)
        self.assertEqual(cheque.holder_partner_id, self.supplier)
        self.reverse(endorsed)
        self.assertEqual((cheque.state, cheque.holder_partner_id.id, cheque.carrying_balance),
                         ('portfolio', False, 1000.0))
        self.assertEqual(self.lines(endorsed.reversal_move_id), [
            ('101001', 1000.0, 0.0, 1000.0, 'TRY'),
            ('320000', 0.0, 1000.0, -1000.0, 'TRY'),
        ])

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
        self.assertEqual(self.lines(collected.move_id), [
            ('101002', 0.0, 40000.0, -1000.0, 'USD'),
            ('102010', 50000.0, 0.0, 1000.0, 'USD'),
            ('646000', 0.0, 10000.0, -10000.0, 'TRY'),
        ])
        # reversing the collection puts the cheque back at its carrying value
        self.reverse(collected)
        self.assertEqual((cheque.state, cheque.carrying_balance), ('collection', 40000.0))

    def test_51_usd_own_cheque_paid_at_a_higher_rate(self):
        cheque = self.doc('OU-1', 200.0, date(2026, 6, 1), currency=self.usd,
                          direction='issued')
        self.bordro('give', cheque, partner_id=self.supplier.id)
        paid = self.bordro('pay', cheque, day=DAY2, journal_id=self.bank.id)
        self.assertEqual(self.lines(paid.move_id), [
            ('102010', 0.0, 10000.0, -200.0, 'USD'),
            ('103000', 8000.0, 0.0, 200.0, 'USD'),
            ('656000', 2000.0, 0.0, 2000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('paid', 0.0))

    def test_52_usd_endorsement(self):
        cheque = self.doc('U-1', 1000.0, currency=self.usd)
        self.bordro('receive', cheque, partner_id=self.customer.id)
        endorsed = self.bordro('endorse', cheque, day=DAY2, partner_id=self.supplier.id)
        self.assertEqual(self.lines(endorsed.move_id), [
            ('101001', 0.0, 40000.0, -1000.0, 'USD'),
            ('320000', 50000.0, 0.0, 1000.0, 'USD'),
            ('646000', 0.0, 10000.0, -10000.0, 'TRY'),
        ])
        self.assertEqual(cheque.carrying_balance, 0.0)

    def test_53_usd_unpaid_and_returned(self):
        cheque = self.doc('U-1', 1000.0, currency=self.usd)
        self.bordro('receive', cheque, partner_id=self.customer.id)
        # from one state account to another: the carrying value, no difference
        bounced = self.bordro('unpaid', cheque, day=DAY2)
        self.assertEqual(self.lines(bounced.move_id), [
            ('101001', 0.0, 40000.0, -1000.0, 'USD'),
            ('128001', 40000.0, 0.0, 1000.0, 'USD'),
        ])
        returned = self.bordro('return_customer', cheque, day=DAY2)
        self.assertEqual(self.lines(returned.move_id), [
            ('120000', 50000.0, 0.0, 1000.0, 'USD'),
            ('128001', 0.0, 40000.0, -1000.0, 'USD'),
            ('646000', 0.0, 10000.0, -10000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('returned', 0.0))

    def lower_rate(self):
        # 1 USD = 40 TRY again from 1 May
        self.env['res.currency.rate'].sudo().create({
            'name': date(2026, 4, 30), 'rate': 0.025, 'currency_id': self.usd.id,
            'company_id': self.company.id})

    def test_54_usd_collected_and_returned_at_a_lower_rate(self):
        self.lower_rate()
        cheque = self.doc('U-1', 1000.0, currency=self.usd)
        self.bordro('receive', cheque, day=DAY2, partner_id=self.customer.id)
        self.assertEqual(cheque.carrying_balance, 50000.0)
        # collected at 40 after it entered at 50: the loss goes to 656
        collected = self.bordro('collect_bank', cheque, day=DUE, journal_id=self.bank.id)
        self.assertEqual(self.lines(collected.move_id), [
            ('101001', 0.0, 50000.0, -1000.0, 'USD'),
            ('102010', 40000.0, 0.0, 1000.0, 'USD'),
            ('656000', 10000.0, 0.0, 10000.0, 'TRY'),
        ])
        self.assertEqual((cheque.state, cheque.carrying_balance), ('collected', 0.0))
        other = self.doc('U-2', 1000.0, currency=self.usd)
        self.bordro('receive', other, day=DAY2, partner_id=self.customer.id)
        returned = self.bordro('return_customer', other, day=DUE)
        self.assertEqual(self.lines(returned.move_id), [
            ('101001', 0.0, 50000.0, -1000.0, 'USD'),
            ('120000', 40000.0, 0.0, 1000.0, 'USD'),
            ('656000', 10000.0, 0.0, 10000.0, 'TRY'),
        ])
        self.assertEqual((other.state, other.carrying_balance), ('returned', 0.0))

    def test_55_usd_endorsed_comes_back_unpaid_at_another_rate(self):
        self.lower_rate()
        cheque = self.doc('U-1', 1000.0, currency=self.usd)
        self.bordro('receive', cheque, partner_id=self.customer.id)
        self.bordro('endorse', cheque, day=DAY2, partner_id=self.supplier.id)
        self.assertEqual(cheque.carrying_balance, 0.0)
        # handed back on 4 May at 40: the supplier's payable is credited back at the day's
        # rate, and the cheque enters 128 at that value
        bounced = self.bordro('unpaid', cheque, day=DUE)
        self.assertEqual(self.lines(bounced.move_id), [
            ('128001', 40000.0, 0.0, 1000.0, 'USD'),
            ('320000', 0.0, 40000.0, -1000.0, 'USD'),
        ])
        supplier_line = bounced.move_id.line_ids.filtered(lambda line: line.credit)
        self.assertEqual(supplier_line.partner_id, self.supplier)
        self.assertEqual((cheque.state, cheque.carrying_balance, cheque.holder_partner_id.id),
                         ('unpaid', 40000.0, False))

    # -- companies ------------------------------------------------------------------------------

    def test_60_companies_kept_apart(self):
        mine = self.received('C-1')
        other = self.env['complete.tr.cheque'].sudo().create({
            'name': 'B-1', 'amount': 500.0, 'due_date': DUE,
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
        # a bordro of one company does not take the document of another
        with self.assertRaises((UserError, ValidationError)):
            bordro = self.env['complete.tr.cheque.bordro'].sudo().create({
                'operation': 'receive', 'date': DAY1, 'company_id': self.company.id,
                'partner_id': self.customer.id, 'document_ids': [Command.set(other.ids)]})
            bordro.action_tr_post()
        self.assertEqual(other.sudo().state, 'draft')


TR_ACCOUNT_FIELDS = STATE_FIELDS[:8]
TR_ACCOUNT_NAMES = [
    'Portföydeki Çekler', 'Tahsile Verilen Çekler', 'Teminata Verilen Çekler',
    'Karşılıksız Çekler', 'Portföydeki Senetler', 'Tahsile Verilen Senetler',
    'Teminata Verilen Senetler', 'Protestolu Senetler']


@tagged('post_install', '-at_install')
class TestTrChequeTurkish(TransactionCase):
    """A database begun in English: Turkish is installed after the module and its chart."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.had_turkish = bool(cls.env['res.lang']._lang_get('tr_TR'))
        cls.company = cls._tr_company('Türkçe Deneme A.Ş.')
        cls.company_b = cls._tr_company('İkinci Türkçe A.Ş.')

    @classmethod
    def _tr_company(cls, name):
        company = cls.env['res.company'].create({
            'name': name, 'country_id': cls.env.ref('base.tr').id,
            'currency_id': cls.env.ref('base.TRY').id})
        cls.env.user.company_ids |= company
        cls.env['account.chart.template'].try_loading('tr', company=company,
                                                      install_demo=False)
        return company

    def install_turkish(self):
        """The language installed as Settings > Languages does (the terms of this module)."""
        self.env['res.lang']._activate_lang('tr_TR')
        self.env['ir.module.module'].search(
            [('name', '=', 'complete_l10n_tr_cheques')])._update_translations(['tr_TR'])
        self.env.invalidate_all()

    def names(self, company, lang='tr_TR'):
        env = self.env(context=dict(self.env.context, lang=lang))
        return ([env['account.account'].browse(company[f].id).name for f in TR_ACCOUNT_FIELDS],
                env['account.journal'].browse(company.tr_chq_journal_id.id).name)

    def test_turkish_installed_after_the_module(self):
        company = self.company
        portfolio = company.tr_chq_portfolio_account_id
        if not self.had_turkish:
            # a database without Turkish: the defaults are made in English
            self.assertEqual(portfolio.name, 'Cheques in portfolio')
        self.install_turkish()
        tr = self.env(context=dict(self.env.context, lang='tr_TR',
                                   allowed_company_ids=company.ids))
        self.assertEqual(self.names(company), (TR_ACCOUNT_NAMES, 'Çek ve Senet İşlemleri'))
        # a second company on the chart too
        self.assertEqual(self.names(self.company_b),
                         (TR_ACCOUNT_NAMES, 'Çek ve Senet İşlemleri'))
        # English stays English
        self.assertEqual(portfolio.with_context(lang='en_US').name, 'Cheques in portfolio')
        # the title of an operation opened from a document
        cheque = tr['complete.tr.cheque'].create({
            'name': 'T-1', 'amount': 10.0, 'due_date': DUE, 'company_id': company.id,
            'currency_id': company.currency_id.id})
        action = cheque.with_context(tr_operation='receive').action_tr_operation()
        self.assertEqual(action['name'], 'Müşteriden Alındı')
        # the filter of the notes (senet) and the remark of a document
        arch = tr['complete.tr.cheque'].get_views([(False, 'search')])['views']['search']['arch']
        self.assertEqual(etree.fromstring(arch).xpath("//filter[@name='notes']")[0].get('string'),
                         'Senetler')
        self.assertEqual(tr['complete.tr.cheque']._fields['note'].get_description(tr)['string'],
                         'Açıklama')
        # the module's description page has a Turkish part
        module = tr['ir.module.module'].search([('name', '=', 'complete_l10n_tr_cheques')])
        self.assertIn('Türkiye çek ve senet portföyü', module.description_html)

    def test_names_of_the_user_kept_and_hook_idempotent(self):
        company = self.company_b
        renamed = company.tr_chq_collection_account_id
        translated = company.tr_chq_unpaid_account_id
        journal = company.tr_chq_journal_id
        # the user renamed an account in English, and translated another one himself
        renamed.with_context(lang='en_US').name = 'Bankadaki Çekler'
        if self.env['res.lang']._lang_get('tr_TR'):
            # Turkish was already active at setup, so the default tr_TR term is already stored.
            renamed.with_context(lang='tr_TR').name = 'Bankadaki Çekler'
        self.env['res.lang']._activate_lang('tr_TR')
        translated.update_field_translations(
            'name', {'en_US': 'Cheques without funds', 'tr_TR': 'Karşılıksız Kalan Çekler'})
        journal.update_field_translations(
            'name', {'en_US': 'Cheque and Note Operations', 'tr_TR': 'Çek Senet Defteri'})
        self.install_turkish()
        accounts, journal_name = self.names(company)
        expected = list(TR_ACCOUNT_NAMES)
        expected[1] = 'Bankadaki Çekler'
        expected[3] = 'Karşılıksız Kalan Çekler'
        self.assertEqual((accounts, journal_name), (expected, 'Çek Senet Defteri'))
        self.assertEqual(renamed.with_context(lang='en_US').name, 'Bankadaki Çekler')
        # the other company is translated as usual
        self.assertEqual(self.names(self.company)[0], TR_ACCOUNT_NAMES)
        # a second run, by the hook or by the setup, changes nothing
        before = (self.names(company), self.names(company, 'en_US'),
                  self.names(self.company), self.names(self.company, 'en_US'))
        self.install_turkish()
        (company | self.company)._tr_chq_setup()
        self.env.invalidate_all()
        self.assertEqual((self.names(company), self.names(company, 'en_US'),
                          self.names(self.company), self.names(self.company, 'en_US')), before)
