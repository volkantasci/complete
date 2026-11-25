# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""The Turkish year-end steps on a small company with the Community chart ``tr``."""
from collections import Counter

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged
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
        cls.try_currency = cls.env.ref('base.TRY')
        cls.eur = cls.env.ref('base.EUR')
        (cls.try_currency | cls.eur).active = True
        cls.company = cls.env['res.company'].create({
            'name': 'Kapanış Deneme A.Ş.', 'country_id': cls.env.ref('base.tr').id,
            'currency_id': cls.try_currency.id})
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
        # the steps run as an accounting administrator, not as the superuser
        cls.manager = cls.company_user(
            'tr_closing_manager', 'account.group_account_manager,account.group_account_user')
        cls.env = cls.env(user=cls.manager)

    @classmethod
    def company_user(cls, login, groups):
        return new_test_user(
            cls.env, login=login, groups=f'base.group_user,{groups}',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])

    # -- helpers --------------------------------------------------------------------------------

    def account(self, prefix, company=None):
        company = company or self.company
        accounts = self.env['account.account'].with_company(company).search([
            ('company_ids', 'parent_of', company.id), ('code', '=like', f'{prefix}%')])
        self.assertTrue(accounts, f'no account {prefix}')
        return accounts.sorted(lambda a: (len(a.code), a.code))[0]

    def entry(self, date, *lines, company=None, post=True):
        """An entry; each line is (account or prefix, amount debit-positive[, partner[, extra
        values]])."""
        company = company or self.company
        journal = self.journal if company == self.company else self.env['account.journal'].search(
            [('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
        commands = []
        for target, amount, *more in lines:
            account = target if not isinstance(target, str) else self.account(target, company)
            values = {
                'account_id': account.id, 'name': 'test',
                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0),
                'partner_id': more[0].id if more and more[0] else False,
            }
            if len(more) > 1:
                values.update(more[1])
            commands.append(Command.create(values))
        move = self.env['account.move'].with_company(company).create({
            'move_type': 'entry', 'journal_id': journal.id, 'date': date,
            'line_ids': commands})
        if post:
            move.action_post()
        return move

    def balance(self, prefix, date=END, date_from=None, company=None, field='balance'):
        company = company or self.company
        domain = [('company_id', '=', company.id), ('parent_state', '=', 'posted'),
                  ('date', '<=', date)]
        if date_from:
            domain.append(('date', '>=', date_from))
        lines = self.env['account.move.line'].search(domain)
        return round(sum(line[field] for line in lines
                         if line.account_id.with_company(company).code.startswith(prefix)), 2)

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
        rows = self.env['account.move.line']._read_group(
            [('company_id', '=', self.company.id), ('parent_state', '=', 'posted'),
             ('date', '<=', END)], ['account_id'], ['balance:sum'])
        self.assertTrue(rows)
        for account, balance in rows:
            self.assertAlmostEqual(balance, 0.0, 2, account.code)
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

    # -- the review's cases ---------------------------------------------------------------------

    def test_closing_created_through_the_form(self):
        """Menu > New: every configuration keeps its step and the template's draft check."""
        template = self.env.ref('complete_l10n_tr_closing.tr_year_end_template')
        Closing = self.env['account.fiscalyear.closing'].with_context(
            default_closing_template_id=template.id)
        with Form(Closing, view='account_fiscal_year_closing.view_account_fiscalyear_closing_form'
                  ) as form:
            form.year = YEAR
        closing = form.record
        self.assertTrue(closing.tr_stepwise)
        self.assertTrue(closing.check_draft_moves)
        self.assertEqual(closing.move_config_ids.sorted('sequence').mapped('tr_step'),
                         ['reflect', 'result', 'tax', 'transfer', 'closing', 'opening'])
        self.assertEqual(closing.date_end.isoformat(), END)
        self.profit_year()
        self.run_steps(closing)
        self.assertEqual(closing.state, 'posted')

    def test_open_year_copies_the_draft_check(self):
        self.assertTrue(self.open_year().check_draft_moves)

    def test_opening_posted_from_the_entry_form(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing, until='closing')
        opening = self.step(closing, 'opening')
        opening.action_tr_generate()
        opening.move_id.action_post()  # not the step's button
        self.assertEqual(opening.tr_state, 'posted')
        self.assertEqual(closing.state, 'posted')
        receivable = self.lines_of(opening.move_id, '120')
        self.assertTrue(receivable.reconciled)
        open_items = self.env['account.move.line'].search([
            ('company_id', '=', self.company.id), ('account_id', '=', receivable.account_id.id),
            ('reconciled', '=', False), ('parent_state', '=', 'posted')])
        self.assertEqual(round(sum(open_items.mapped('amount_residual')), 2), 30000)

    def test_direct_reversal_out_of_order_refused(self):
        self.profit_year()
        closing = self.open_year()
        reflect, result = self.step(closing, 'reflect'), self.step(closing, 'result')
        reflect.action_tr_generate()
        reflect.move_id.action_post()
        self.assertEqual(reflect.tr_state, 'posted')
        result.action_tr_generate()
        with self.assertRaisesRegex(UserError, 'later steps'):
            reflect.move_id._reverse_moves(cancel=True)

    def test_stale_draft_refused(self):
        self.profit_year()
        closing = self.open_year()
        self.run_steps(closing, until='reflect')
        result = self.step(closing, 'result')
        result.action_tr_generate()
        self.entry(f'{YEAR}-12-30', ('102', 500), ('600', -500))
        with self.assertRaisesRegex(UserError, 'changed since'):
            result.action_tr_post()
        with self.assertRaisesRegex(UserError, 'changed since'):
            result.move_id.action_post()
        result.action_tr_discard()
        result.action_tr_generate()
        result.action_tr_post()
        self.assertEqual(self.balance('690'), -42700)

    def test_late_entry_named_by_the_closing_step(self):
        self.profit_year()
        closing = self.open_year()
        self.run_steps(closing, until='transfer')
        self.entry(f'{YEAR}-12-30', ('102', 500), ('600', -500))
        with self.assertRaisesRegex(UserError, 'after the earlier steps were posted'):
            self.step(closing, 'closing').action_tr_generate()

    def test_empty_step_that_now_has_balances(self):
        self.loss_year()
        self.entry(f'{YEAR}-06-01', ('770', -6000), ('780', -1500), ('632', 6000), ('660', 1500))
        closing = self.open_year()
        self.run_steps(closing, until='reflect')
        self.assertEqual(self.step(closing, 'reflect').tr_state, 'empty')
        self.entry(f'{YEAR}-06-02', ('770', 100), ('102', -100))
        with self.assertRaisesRegex(UserError, 'found nothing to close'):
            self.step(closing, 'result').action_tr_generate()

    def test_cancelled_closing_refused(self):
        self.profit_year()
        closing = self.open_year()
        closing.button_cancel()
        self.assertEqual(closing.state, 'cancelled')
        with self.assertRaisesRegex(UserError, 'cancelled'):
            self.step(closing, 'reflect').action_tr_generate()

    def test_tax_provision_locked_once_generated(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing, until='result')
        self.step(closing, 'tax').action_tr_generate()
        self.assertTrue(closing.tr_tax_locked)
        with self.assertRaisesRegex(UserError, 'tax step is already generated'):
            closing.tr_tax_provision = 9000
        closing.tr_tax_provision = 8440  # the same amount is accepted
        self.step(closing, 'tax').action_tr_discard()
        self.assertFalse(closing.tr_tax_locked)
        closing.tr_tax_provision = 9000

    def test_closing_with_posted_entries_not_deleted(self):
        self.profit_year()
        closing = self.open_year()
        self.run_steps(closing, until='reflect')
        self.step(closing, 'reflect').action_tr_reverse()
        closing.button_cancel()
        with self.assertRaisesRegex(UserError, 'cannot be deleted'):
            closing.unlink()

    def test_reversal_refused_once_the_next_year_runs(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        following = self.env['account.fiscalyear.closing']._tr_open_year(YEAR + 1, self.company)
        self.step(following, 'reflect').action_tr_generate()
        with self.assertRaisesRegex(UserError, 'later year'):
            self.step(closing, 'opening').action_tr_reverse()
        self.step(following, 'reflect').action_tr_reverse()
        self.step(closing, 'opening').action_tr_reverse()
        self.assertEqual(self.step(closing, 'opening').tr_state, 'reversed')

    def test_reverse_every_step_back(self):
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        closing_move = self.step(closing, 'closing').move_id
        opening_move = self.step(closing, 'opening').move_id
        for name in ('opening', 'closing', 'transfer', 'tax'):
            self.step(closing, name).action_tr_reverse()
            self.assertEqual(self.step(closing, name).tr_state, 'reversed', name)
        # the mirror reconciliation is undone: no closing line is matched with the opening
        receivable = self.lines_of(closing_move, '120')
        matched = (receivable.matched_debit_ids.debit_move_id
                   | receivable.matched_credit_ids.credit_move_id)
        self.assertFalse(matched.move_id & opening_move)
        self.assertEqual(self.balance('690'), -42200)
        for code in ('691', '692', '590', '370'):
            self.assertEqual(self.balance(code, OPENING), 0.0, code)
        self.assertEqual(self.balance('120'), 30000)
        self.assertEqual(self.balance('120', OPENING), 30000)
        self.assertEqual(closing.state, 'calculated')
        # and the steps run again
        for name in ('tax', 'transfer', 'closing', 'opening'):
            self.step(closing, name).action_tr_generate()
            self.step(closing, name).action_tr_post()
        self.assertEqual(self.balance('590', OPENING), -(42200 - 8440))

    def test_draft_entries_of_the_year_refused(self):
        self.profit_year()
        self.entry(f'{YEAR}-11-01', ('102', 10), ('600', -10), post=False)
        closing = self.open_year()
        with self.assertRaisesRegex(UserError, 'draft entries'):
            self.step(closing, 'reflect').action_tr_generate()

    def test_second_company_kept_apart(self):
        other = self.env['res.company'].sudo().create({
            'name': 'Başka Şirket A.Ş.', 'country_id': self.env.ref('base.tr').id,
            'currency_id': self.try_currency.id})
        self.env.user.sudo().company_ids |= other
        self.env = self.env(context=dict(self.env.context,
                                         allowed_company_ids=[self.company.id, other.id]))
        self.env['account.chart.template'].sudo().try_loading('tr', company=other,
                                                             install_demo=False)
        self.entry(f'{YEAR}-05-01', ('102', 5000, None), ('600', -4000), ('770', -1000),
                   company=other)
        self.profit_year()
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        self.assertEqual(closing.move_ids.line_ids.company_id, self.company)
        self.assertEqual(self.balance('600', company=other), -4000)
        self.assertEqual(self.balance('770', company=other), -1000)
        self.assertEqual(self.balance('590', OPENING), -(42200 - 8440))

    def test_foreign_currency_residue(self):
        """50 EUR still owed whose company-currency balance is zero after the rates moved."""
        self.profit_year()
        eur = {'currency_id': self.eur.id}
        self.entry(f'{YEAR}-09-01', ('120', 1000, self.customer, dict(eur, amount_currency=100)),
                   ('600', -1000))
        self.entry(f'{YEAR}-10-01', ('102', 1000),
                   ('120', -1000, self.customer, dict(eur, amount_currency=-50)))
        closing = self.open_year(tr_tax_provision=8440)
        self.run_steps(closing)
        closing_line = self.lines_of(self.step(closing, 'closing').move_id, '120').filtered(
            lambda line: line.currency_id == self.eur)
        self.assertEqual((closing_line.debit, closing_line.credit), (0.0, 0.0))
        self.assertEqual(closing_line.amount_currency, -50)
        opening_line = self.lines_of(self.step(closing, 'opening').move_id, '120').filtered(
            lambda line: line.currency_id == self.eur)
        self.assertEqual(opening_line.amount_currency, 50)
        euros = self.env['account.move.line'].search([
            ('company_id', '=', self.company.id), ('parent_state', '=', 'posted'),
            ('currency_id', '=', self.eur.id), ('date', '<=', OPENING)])
        self.assertEqual(round(sum(euros.mapped('amount_currency')), 2), 50)
        self.assertEqual(round(sum(euros.filtered(
            lambda line: line.date.isoformat() <= END).mapped('amount_currency')), 2), 0.0)

    def test_ordinary_posting_by_users_without_closing_rights(self):
        """Invoicing users and accountants post and reverse ordinary entries and invoices; the
        closing models (accounting administrators only) are never read for them."""
        for login, group in (('tr_cl_invoicing', 'account.group_account_invoice'),
                             ('tr_cl_accountant', 'account.group_account_user')):
            user = self.company_user(login, group)
            env = self.env(user=user)
            move = self.entry(f'{YEAR}-04-01', ('102', 100), ('600', -100), post=False)
            move = move.with_env(env)
            move.action_post()
            self.assertEqual(move.state, 'posted')
            reversal = move._reverse_moves(cancel=True)
            self.assertEqual(reversal.state, 'posted')
            invoice = env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': self.customer.id,
                'invoice_date': f'{YEAR}-04-02',
                'invoice_line_ids': [Command.create({
                    'name': 'Danışmanlık', 'quantity': 1, 'price_unit': 250,
                    'tax_ids': [Command.clear()]})],
            })
            invoice.action_post()
            self.assertEqual(invoice.state, 'posted', login)

    def test_step_entry_refused_to_non_administrators(self):
        self.profit_year()
        closing = self.open_year()
        reflect = self.step(closing, 'reflect')
        reflect.action_tr_generate()
        accountant = self.company_user('tr_cl_accountant2', 'account.group_account_user')
        with self.assertRaises(AccessError):
            reflect.move_id.with_user(accountant).action_post()
        # a superuser environment (a cron, a script as OdooBot) is let through
        reflect.move_id.with_user(accountant).sudo().action_post()
        self.assertEqual(reflect.tr_state, 'posted')
        with self.assertRaises(AccessError):
            reflect.move_id.with_user(accountant)._reverse_moves(cancel=True)

    def test_second_reversal_refused(self):
        self.profit_year()
        closing = self.open_year()
        reflect = self.step(closing, 'reflect')
        self.run_steps(closing, until='reflect')
        first = reflect.move_id
        reflect.action_tr_reverse()
        with self.assertRaisesRegex(UserError, 'already reversed'):
            first._reverse_moves(cancel=True)
        with self.assertRaisesRegex(UserError, 'Only a posted step'):
            reflect.action_tr_reverse()
        self.assertEqual(reflect.tr_state, 'reversed')
