# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The Turkish year-end steps on a small company with the Community chart ``tr``."""
from collections import Counter

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger
from psycopg2 import IntegrityError

YEAR = 2025
END = f'{YEAR}-12-31'
OPENING = f'{YEAR + 1}-01-01'


@tagged('post_install', '-at_install')
class TestTrClosingSteps(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'Kapanış Deneme A.Ş.', 'country_id': cls.env.ref('base.tr').id})
        cls.env.user.company_ids |= cls.company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[cls.company.id]))
        cls.env['account.chart.template'].try_loading('tr', company=cls.company,
                                                      install_demo=False)
        cls.journal = cls.env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', '=', 'general')], limit=1)
        cls.customer = cls.env['res.partner'].create({'name': 'Alıcı Ltd.'})
        cls.supplier = cls.env['res.partner'].create({'name': 'Satıcı Ltd.'})
        Account = cls.env['account.account'].with_company(cls.company)
        # a company's own sub-accounts, seven digits under the six-digit ledgers
        cls.rent = Account.create({'code': '7700001', 'name': 'Kira giderleri',
                                   'account_type': 'expense'})
        cls.service_sales = Account.create({'code': '6000001', 'name': 'Hizmet satışları',
                                            'account_type': 'income'})

    # -- helpers --------------------------------------------------------------------------------

    def account(self, prefix):
        accounts = self.env['account.account'].with_company(self.company).search([
            ('company_ids', 'parent_of', self.company.id), ('code', '=like', f'{prefix}%')])
        self.assertTrue(accounts, f'no account {prefix}')
        return accounts.sorted(lambda a: (len(a.code), a.code))[0]

    def entry(self, date, *lines):
        """Post an entry; each line is (account or prefix, amount debit-positive, partner)."""
        commands = []
        for target, amount, *partner in lines:
            account = target if not isinstance(target, str) else self.account(target)
            commands.append(Command.create({
                'account_id': account.id, 'name': 'test',
                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0),
                'partner_id': partner[0].id if partner else False,
            }))
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.journal.id, 'date': date,
            'line_ids': commands})
        move.action_post()
        return move

    def balance(self, prefix, date=END, date_from=None):
        domain = [('company_id', '=', self.company.id), ('parent_state', '=', 'posted'),
                  ('date', '<=', date)]
        if date_from:
            domain.append(('date', '>=', date_from))
        lines = self.env['account.move.line'].search(domain)
        return round(sum(line.balance for line in lines
                         if line.account_id.with_company(self.company).code.startswith(prefix)), 2)

    def profit_year(self):
        """Entries in classes 1 to 7: a profit of 42 200 before tax."""
        self.entry(f'{YEAR}-01-02', ('102', 100000), ('500', -100000))
        self.entry(f'{YEAR}-02-01', ('153', 10000), ('320', -10000, self.supplier))
        self.entry(f'{YEAR}-02-01', ('150', 20000), ('320', -20000, self.supplier))
        self.entry(f'{YEAR}-03-01', ('120', 60000, self.customer), ('600', -40000),
                   (self.service_sales, -10000), ('391', -10000))
        self.entry(f'{YEAR}-03-15', ('621', 4000), ('153', -4000))
        self.entry(f'{YEAR}-04-01', ('710', 8000), ('150', -8000))
        self.entry(f'{YEAR}-04-30', ('720', 5000), ('335', -5000))
        self.entry(f'{YEAR}-05-01', ('730', 2000), ('760', 1000), ('770', 1000),
                   (self.rent, 2000), ('780', 500), ('102', -6500))
        # a reflection already posted during the year: only the rest is reflected at the end
        self.entry(f'{YEAR}-06-30', ('632', 1000), ('771', -1000))
        self.entry(f'{YEAR}-07-01', ('102', 700), ('642', -700))
        self.entry(f'{YEAR}-08-01', ('102', 30000), ('120', -30000, self.customer))

    def loss_year(self):
        """A loss of 6 500."""
        self.entry(f'{YEAR}-01-02', ('102', 20000), ('500', -20000))
        self.entry(f'{YEAR}-03-01', ('120', 1200, self.customer), ('600', -1000), ('391', -200))
        self.entry(f'{YEAR}-05-01', ('770', 6000), ('780', 1500), ('102', -7500))

    def open_year(self, **values):
        closing = self.env['account.fiscalyear.closing']._tr_open_year(YEAR, self.company)
        closing.write(values)
        return closing

    def lines_of(self, move, prefix):
        return move.line_ids.filtered(lambda line: line.account_id.code.startswith(prefix))

    def step(self, closing, name):
        return closing.move_config_ids.filtered(lambda s: s.tr_step == name)

    def run_steps(self, closing, until=None):
        for config in closing.move_config_ids.sorted('sequence'):
            config.action_tr_generate()
            if config.tr_state == 'draft':
                config.action_tr_post()
            if config.tr_step == until:
                break

    def assert_income_statement_closed(self):
        for prefix in '67':
            self.assertEqual(self.balance(prefix, date_from=f'{YEAR}-01-01'), 0.0, prefix)
            self.assertEqual(self.balance(prefix), 0.0, prefix)
        for code in ('690', '691', '692', '710', '711', '770', '771', '7700001'):
            self.assertEqual(self.balance(code), 0.0, code)

    # -- tests ----------------------------------------------------------------------------------

    def test_defaults_on_the_chart(self):
        rules = self.env['complete.tr.reflection.rule'].search(
            [('company_id', '=', self.company.id)])
        self.assertEqual(len(rules), 9)
        self.assertEqual(rules.filtered(lambda r: r.reflection_prefix == '771').target_prefix,
                         '632')
        closing = self.open_year()
        self.assertEqual(closing.move_config_ids.mapped('tr_step'),
                         ['reflect', 'result', 'tax', 'transfer', 'closing', 'opening'])
        self.assertEqual(self.step(closing, 'opening').date.isoformat(), OPENING)

    def test_profit_year(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        self.assertEqual(closing.state, 'posted')
        self.assertTrue(all(s.tr_state == 'posted' for s in closing.move_config_ids))
        # the reflection: 151 receives the production costs, 632 the general expenses
        self.assertEqual(self.balance('151'), 0.0)  # closed by the closing entry
        reflect = self.step(closing, 'reflect').move_id
        on_151 = sum(reflect.line_ids.filtered(lambda line: line.account_id.code == '151000')
                     .mapped('balance'))
        self.assertEqual(on_151, 15000)
        on_632 = sum(reflect.line_ids.filtered(lambda line: line.account_id.code == '632000')
                     .mapped('balance'))
        self.assertEqual(on_632, 2000)
        self.assert_income_statement_closed()
        transfer = self.step(closing, 'transfer').move_id
        line_590 = self.lines_of(transfer, '590')
        self.assertEqual(line_590.credit, 42200 - 8440)
        self.assertFalse(self.lines_of(transfer, '591'))
        # after the closing entry every balance sheet account is zero at the year end
        for prefix in '12345':
            for line in self.env['account.move.line'].search([
                    ('company_id', '=', self.company.id), ('date', '<=', END)]):
                code = line.account_id.code
                if code.startswith(prefix):
                    self.assertEqual(self.balance(code), 0.0, code)
        # the opening entry brings them back; 590 waits for the general assembly
        self.assertEqual(self.balance('590', OPENING), -(42200 - 8440))
        self.assertEqual(self.balance('370', OPENING), -8440)
        self.assertEqual(self.balance('570', OPENING), 0.0)
        self.assertEqual(self.balance('120', OPENING), 30000)
        self.assertEqual(self.balance('151', OPENING), 15000)

    def test_profit_to_570_when_chosen(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440, tr_profit_to_570=True)
        self.run_steps(closing)
        self.assertEqual(self.balance('590', OPENING), 0.0)
        self.assertEqual(self.balance('570', OPENING), -(42200 - 8440))

    def test_loss_year(self):
        self.loss_year()
        closing = self.open_year()
        self.run_steps(closing)
        self.assert_income_statement_closed()
        transfer = self.step(closing, 'transfer').move_id
        line_591 = self.lines_of(transfer, '591')
        self.assertEqual(line_591.debit, 6500)
        self.assertFalse(self.lines_of(transfer, '590'))
        # the regulation moves the loss to 580 in the following period
        self.assertEqual(self.balance('591', OPENING), 0.0)
        self.assertEqual(self.balance('580', OPENING), 6500)

    def test_opening_mirrors_closing(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        closing_move = self.step(closing, 'closing').move_id
        opening_move = self.step(closing, 'opening').move_id
        self.assertEqual(closing_move.date.isoformat(), END)
        self.assertEqual(opening_move.date.isoformat(), OPENING)

        def shape(move, sign):
            return Counter((line.account_id.id, line.partner_id.id, round(sign * line.balance, 2))
                           for line in move.line_ids)
        self.assertEqual(shape(closing_move, -1), shape(opening_move, 1))
        # the receivable lines of the two entries are reconciled with each other, so the
        # customer's original entry stays the open item
        receivable = opening_move.line_ids.filtered(lambda line: line.account_id.code == '120000')
        self.assertTrue(receivable.reconciled)
        self.assertEqual(receivable.partner_id, self.customer)
        open_items = self.env['account.move.line'].search([
            ('company_id', '=', self.company.id), ('account_id', '=', receivable.account_id.id),
            ('reconciled', '=', False), ('parent_state', '=', 'posted')])
        self.assertEqual(round(sum(open_items.mapped('amount_residual')), 2), 30000)
        self.assertNotIn(closing_move, open_items.move_id)

    def test_step_refused_without_the_earlier_one(self):
        self.profit_year()
        closing = self.open_year()
        with self.assertRaisesRegex(UserError, 'earlier steps'):
            self.step(closing, 'result').action_tr_generate()
        self.step(closing, 'reflect').action_tr_generate()
        # generated but not posted is not enough
        with self.assertRaisesRegex(UserError, 'earlier steps'):
            self.step(closing, 'result').action_tr_generate()
        with self.assertRaisesRegex(UserError, 'earlier steps'):
            self.step(closing, 'opening').action_tr_generate()
        # the OCA buttons that run everything at once are refused
        with self.assertRaises(UserError):
            closing.button_calculate()

    def test_second_run_refused(self):
        self.profit_year()
        closing = self.open_year()
        reflect = self.step(closing, 'reflect')
        reflect.action_tr_generate()
        with self.assertRaisesRegex(UserError, 'already ran'):
            reflect.action_tr_generate()
        reflect.action_tr_post()
        with self.assertRaisesRegex(UserError, 'already ran'):
            reflect.action_tr_generate()
        # a second closing of the same year and company is refused too
        with self.assertRaises(IntegrityError), self.cr.savepoint(), mute_logger('odoo.sql_db'):
            self.open_year()
        # after a reversal the step may run again; the old entry and its reversal stay
        first = reflect.move_id
        reflect.action_tr_reverse()
        self.assertEqual(reflect.tr_state, 'reversed')
        reflect.action_tr_generate()
        self.assertNotEqual(reflect.move_id, first)
        self.assertEqual(reflect.tr_state, 'draft')
        # a draft may be discarded and generated again
        reflect.action_tr_discard()
        self.assertEqual(reflect.tr_state, 'todo')
        reflect.action_tr_generate()
        self.assertEqual(reflect.tr_state, 'draft')

    def test_reversal_restores_balances(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        prefixes = ('151', '600', '6000001', '632', '690', '710', '711', '770', '771', '7700001')
        before = {prefix: self.balance(prefix) for prefix in prefixes}
        self.run_steps(closing, until='result')
        self.assertEqual(self.balance('690'), -42200)
        with self.assertRaisesRegex(UserError, 'later steps'):
            self.step(closing, 'reflect').action_tr_reverse()
        self.step(closing, 'result').action_tr_reverse()
        self.step(closing, 'reflect').action_tr_reverse()
        self.assertEqual({prefix: self.balance(prefix) for prefix in prefixes}, before)
        self.assertEqual(closing.state, 'draft')

    def test_full_reversal_of_the_opening(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        opening = self.step(closing, 'opening')
        opening.action_tr_reverse()
        self.assertEqual(opening.tr_state, 'reversed')
        self.assertEqual(self.balance('120', OPENING), 0.0)
        self.assertEqual(closing.state, 'calculated')
        opening.action_tr_generate()
        opening.action_tr_post()
        self.assertEqual(self.balance('120', OPENING), 30000)

    def test_unmapped_cost_account_refused(self):
        self.profit_year()
        self.env['complete.tr.reflection.rule'].search([
            ('company_id', '=', self.company.id), ('reflection_prefix', '=', '781')]).active = False
        closing = self.open_year()
        with self.assertRaisesRegex(UserError, '780000'):
            self.step(closing, 'reflect').action_tr_generate()

    def test_nothing_to_reflect(self):
        """A company that books its costs straight to class 6: the step finds nothing."""
        self.loss_year()
        self.entry(f'{YEAR}-06-01', ('770', -6000), ('780', -1500), ('632', 6000), ('660', 1500))
        closing = self.open_year()
        reflect = self.step(closing, 'reflect')
        reflect.action_tr_generate()
        self.assertEqual(reflect.tr_state, 'empty')
        self.assertFalse(reflect.move_id)
        self.step(closing, 'result').action_tr_generate()
        self.assertEqual(self.step(closing, 'result').tr_state, 'draft')
