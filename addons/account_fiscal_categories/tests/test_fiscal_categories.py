# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

import psycopg2
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


class FiscalReportStub:
    """Minimal stand-in for account.report implementing the engine contract
    used by the fiscal handler."""

    def __init__(self, env):
        self.env = env

    def _get_amls(self, domain):
        """Helper indirection kept out of the totals contract itself."""
        return self.env['account.move.line'].search(domain)

    def _fetch_aml_totals(self, domain, options, col_group, date_scope):
        amls = self._get_amls(domain)
        rows = {}
        for aml in amls:
            row = rows.setdefault(aml.account_id.id, {
                'account_id': aml.account_id,
                'debit': 0.0,
                'credit': 0.0,
                'balance': 0.0,
            })
            row['debit'] += aml.debit
            row['credit'] += aml.credit
            row['balance'] += aml.debit - aml.credit
        total = sum(r['balance'] for r in rows.values())
        return total, len(amls), list(rows.values())

    def format_value(self, value, figure_type=None, currency=None):
        return value


@tagged('post_install', '-at_install')
class TestFiscalCategories(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.journal = cls.env['account.journal'].create({
            'name': 'Fiscal Test Journal',
            'code': 'FTSTJ',
            'type': 'general',
        })
        cls.counterpart = cls._create_account(
            'Fiscal Test Counterpart', 'FTST1010', 'asset_cash')
        cls.category = cls.env['account.fiscal.category'].create({
            'name': 'Meal Expense',
            'code': 'MEAL',
        })
        cls.account = cls._create_account(
            'Test Meals Expense', 'FTST6600', 'expense',
            fiscal_category_id=cls.category.id)
        cls.handler = cls.env['account.fiscal.report.handler']
        cls.report = FiscalReportStub(cls.env)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_aml(self, account, move_date, debit=0.0, credit=0.0):
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'date': move_date,
            'line_ids': [
                (0, 0, {
                    'name': 'Fiscal test line',
                    'account_id': account.id,
                    'debit': debit,
                    'credit': credit,
                }),
                (0, 0, {
                    'name': 'Fiscal test counterpart',
                    'account_id': self.counterpart.id,
                    'debit': credit,
                    'credit': debit,
                }),
            ],
        })
        move.action_post()
        return move.line_ids.filtered(lambda ln: ln.account_id == account)

    def _col(self, line, name):
        return next(
            c for c in line['columns']
            if c.get('expression_label') == name or c['name'] == name
        )

    @classmethod
    def _create_account(cls, name, code, account_type, **vals):
        return cls.env['account.account'].create({
            'name': name,
            'code': code,
            'account_type': account_type,
            **vals,
        })

    def _make_rate(self, account, rate, date_from):
        return self.env['account.account.fiscal.rate'].create({
            'rate': rate,
            'date_from': date_from,
            'related_account_id': account.id,
            'company_id': self.company.id,
        })

    def _period_options(self):
        return {
            'date_from': date(2026, 1, 1),
            'date_to': date(2026, 12, 31),
        }

    def _search_amls(self, domain):
        return self.env['account.move.line'].search(domain)

    def _warnings(self, options):
        return self.handler._customize_warnings(self.report, options, [])

    def _make_split_rates(self):
        """25% from 2025-12-01, then 50% from 2026-07-01 (multi-rate)."""
        self._make_rate(self.account, 25.0, date(2025, 12, 1))
        self._make_rate(self.account, 50.0, date(2026, 7, 1))

    # ------------------------------------------------------------------
    # Model tests
    # ------------------------------------------------------------------

    def test_01_unique_code_constraint(self):
        with self.assertRaises((psycopg2.IntegrityError, ValidationError)), self.env.cr.savepoint():
            self.env['account.fiscal.category'].create({
                'name': 'Duplicate Meals',
                'code': 'MEAL',
            })
        # A different code is fine.
        other = self.env['account.fiscal.category'].create({
            'name': 'Gift Expense',
            'code': 'GIFT',
        })
        self.assertEqual(other.display_name, 'GIFT - Gift Expense')

    def test_02_display_name_and_search(self):
        self.assertEqual(self.category.display_name, 'MEAL - Meal Expense')
        # Prefix search on code.
        by_code = self.env['account.fiscal.category'].search([
            ('display_name', 'ilike', 'MEA')])
        self.assertIn(self.category, by_code)
        # Pattern search on name.
        by_name = self.env['account.fiscal.category'].search([
            ('display_name', 'ilike', 'eal Expe')])
        self.assertIn(self.category, by_name)

    def test_03_current_rate(self):
        today = date.today()
        self._make_rate(self.account, 10.0, today - timedelta(days=100))
        self._make_rate(self.account, 30.0, today - timedelta(days=10))
        # Future rate must be ignored.
        self._make_rate(self.account, 99.0, today + timedelta(days=10))
        self.assertAlmostEqual(self.account.current_rate, 30.0)
        # The stored/computed display field still shows 0.0 when the
        # account has no dated rate; the *report* default rate is 100.0%
        # (see test_11, F6.1 / R16).
        plain_account = self._create_account(
            'Plain Account', 'FTST0000', 'expense')
        self.assertEqual(plain_account.current_rate, 0.0)

    def test_04_onchange_clears_fiscal_category(self):
        virtual = self.env['account.account'].new({
            'internal_group': 'liability',
            'fiscal_category_id': self.category.id,
        })
        self.assertTrue(virtual.fiscal_category_id)
        virtual._onchange_internal_group_fiscal_category()
        self.assertFalse(virtual.fiscal_category_id)
        # Asset/expense/income keep the category.
        virtual2 = self.env['account.account'].new({
            'internal_group': 'expense',
            'fiscal_category_id': self.category.id,
        })
        virtual2._onchange_internal_group_fiscal_category()
        self.assertEqual(virtual2.fiscal_category_id, self.category)

    # ------------------------------------------------------------------
    # Report tests
    # ------------------------------------------------------------------

    def test_05_single_rate_report(self):
        self._make_rate(self.account, 50.0, date(2025, 1, 1))
        self._make_aml(self.account, date(2026, 6, 15), debit=1000.0)
        options = self._period_options()
        lines = self.handler._dynamic_lines_generator(self.report, options)
        cat_line = lines[0]
        self.assertEqual(cat_line['level'], 1)
        self.assertTrue(cat_line['unfoldable'])
        self.assertEqual(
            cat_line['expand_function'],
            '_report_expand_unfoldable_line_category_line')
        self.assertAlmostEqual(
            self._col(cat_line, 'total_amount')['no_format'], 1000.0)
        self.assertIsNone(self._col(cat_line, 'rate')['no_format'])
        self.assertAlmostEqual(
            self._col(cat_line, 'deductible_amount')['no_format'], 500.0)
        # Total row
        total_line = [ln for ln in lines if ln['level'] == 0][0]
        self.assertAlmostEqual(
            self._col(total_line, 'total_amount')['no_format'], 1000.0)
        self.assertAlmostEqual(
            self._col(total_line, 'deductible_amount')['no_format'], 500.0)
        # Expand category -> single account line, leaf
        account_lines = self.handler._report_expand_unfoldable_line_category_line(
            self.report, options, cat_line['id'])
        self.assertEqual(len(account_lines), 1)
        acc_line = account_lines[0]
        self.assertFalse(acc_line['unfoldable'])
        self.assertEqual(
            [opt['action'] for opt in acc_line['caret_options']],
            ['open_general_ledger', 'open_journal_items'],
        )
        self.assertEqual(
            [opt['label'] for opt in acc_line['caret_options']],
            ['General Ledger', 'Journal Items'],
        )
        self.assertAlmostEqual(
            self._col(acc_line, 'total_amount')['no_format'], 1000.0)
        self.assertAlmostEqual(
            self._col(acc_line, 'rate')['no_format'], 50.0)
        # F6.2: rate column strictly formatted with 2 decimals.
        self.assertEqual(self._col(acc_line, 'rate')['name'], '50.00%')
        self.assertAlmostEqual(
            self._col(acc_line, 'deductible_amount')['no_format'], 500.0)
        # No multi-rate warning for single rate
        self.handler._custom_options_initializer(self.report, options)
        self.assertFalse(options['multi_rate_in_period'])
        self.assertTrue(options['show_currency_symbol'])
        warnings = self._warnings(options)
        self.assertFalse(warnings)

    def test_06_multi_rate_report(self):
        self._make_split_rates()
        self._make_aml(self.account, date(2026, 3, 1), debit=1000.0)
        self._make_aml(self.account, date(2026, 9, 1), debit=2000.0)
        options = self._period_options()
        self.handler._custom_options_initializer(self.report, options)
        self.assertTrue(options['multi_rate_in_period'])
        self.assertIn(self.account.id, options['multi_rate_accounts'])

        # Warning
        warnings = self._warnings(options)
        self.assertEqual(len(warnings), 1)
        warning = warnings[0]
        self.assertEqual(warning['id'], 'fiscal_multi_rate')
        self.assertEqual(warning['level'], 'info')
        self.assertEqual(warning['action'], 'open_multi_rate_accounts')
        self.assertIsNone(warning['action_param'])

        # Category line: 1000 * 25% + 2000 * 50% = 1250
        lines = self.handler._dynamic_lines_generator(self.report, options)
        cat_line = lines[0]
        self.assertAlmostEqual(
            self._col(cat_line, 'total_amount')['no_format'], 3000.0)
        self.assertAlmostEqual(
            self._col(cat_line, 'deductible_amount')['no_format'], 1250.0)
        total_line = [ln for ln in lines if ln['level'] == 0][0]
        self.assertAlmostEqual(
            self._col(total_line, 'deductible_amount')['no_format'], 1250.0)

        # Account line: unfoldable (2 slices)
        account_lines = self.handler._report_expand_unfoldable_line_category_line(
            self.report, options, cat_line['id'])
        acc_line = account_lines[0]
        self.assertTrue(acc_line['unfoldable'])
        self.assertEqual(
            acc_line['expand_function'],
            '_report_expand_unfoldable_line_account_line')
        self.assertIsNone(self._col(acc_line, 'rate')['no_format'])

        # Slice lines
        slice_lines = self.handler._report_expand_unfoldable_line_account_line(
            self.report, options, acc_line['id'])
        self.assertEqual(len(slice_lines), 2)
        first, second = slice_lines
        self.assertEqual(first['level'], 3)
        self.assertEqual(
            [opt['action'] for opt in first['caret_options']],
            ['open_general_ledger', 'open_journal_items'],
        )
        self.assertAlmostEqual(
            self._col(first, 'total_amount')['no_format'], 1000.0)
        self.assertAlmostEqual(self._col(first, 'rate')['no_format'], 25.0)
        self.assertEqual(self._col(first, 'rate')['name'], '25.00%')
        self.assertAlmostEqual(
            self._col(first, 'deductible_amount')['no_format'], 250.0)
        self.assertAlmostEqual(
            self._col(second, 'total_amount')['no_format'], 2000.0)
        self.assertAlmostEqual(self._col(second, 'rate')['no_format'], 50.0)
        self.assertEqual(self._col(second, 'rate')['name'], '50.00%')
        self.assertAlmostEqual(
            self._col(second, 'deductible_amount')['no_format'], 1000.0)

    def test_07_open_multi_rate_accounts(self):
        self._make_split_rates()
        options = self._period_options()
        self.handler._custom_options_initializer(self.report, options)
        action = self.handler.open_multi_rate_accounts(
            self.report, options, None)
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'account.account')
        self.assertEqual(
            action['domain'], [('id', 'in', [self.account.id])])

    def test_08_open_journal_items(self):
        self._make_rate(self.account, 25.0, date(2026, 7, 1))
        self._make_aml(self.account, date(2026, 3, 1), debit=1000.0)
        self._make_aml(self.account, date(2026, 9, 1), debit=2000.0)
        options = self._period_options()
        # With explicit slice dates.
        action = self.handler.open_journal_items(self.report, options, {
            'res_id': self.account.id,
            'date_from': date(2026, 7, 1),
            'date_to': date(2026, 12, 31),
        })
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'account.move.line')
        amls = self._search_amls(action['domain'])
        self.assertEqual(len(amls), 1)
        self.assertAlmostEqual(sum(amls.mapped('debit')), 2000.0)
        # Without slice dates -> full options period.
        action2 = self.handler.open_journal_items(
            self.report, options, {'res_id': self.account.id})
        amls2 = self._search_amls(action2['domain'])
        self.assertEqual(len(amls2), 2)

    def test_09_caret_options(self):
        caret = self.handler._caret_options_initializer()
        self.assertIn('account.account', caret)
        actions = [o['action'] for o in caret['account.account']]
        self.assertIn('open_general_ledger', actions)
        self.assertIn('open_journal_items', actions)

    def test_10_audit_check_template(self):
        template = self.env.ref(
            'account_fiscal_categories.'
            'account_return_check_template_meal_expense_adjustment')
        self.assertEqual(template.code, 'fiscal_meal_expense_adj')
        self.assertEqual(template.name, 'Review fiscal expense deductions')
        self.assertEqual(
            template.return_type.id,
            self.env.ref('account_reports.audit_working_file_type').id)
        self.assertEqual(
            template.cycle_id.id,
            self.env.ref('account_reports.cycle_operating_expenses').id)

    # ------------------------------------------------------------------
    # F6 regression tests
    # ------------------------------------------------------------------

    def test_11_unrated_account_defaults_full_deductible(self):
        """F6.1 / R16: an account with no dated rate on or before the
        journal item's date defaults to a 100.0% rate, i.e. the
        deductible amount equals the total amount."""
        self._make_aml(self.account, date(2026, 6, 15), debit=1000.0)
        options = self._period_options()
        slices = self.handler._get_rate_slices(
            self.account, date(2026, 1, 1), date(2026, 12, 31))
        self.assertEqual(len(slices), 1)
        self.assertEqual(slices[0]['rate'], 100.0)
        lines = self.handler._dynamic_lines_generator(self.report, options)
        cat_line = lines[0]
        account_lines = self.handler._report_expand_unfoldable_line_category_line(
            self.report, options, cat_line['id'])
        self.assertEqual(len(account_lines), 1)
        acc_line = account_lines[0]
        self.assertAlmostEqual(
            self._col(acc_line, 'rate')['no_format'], 100.0)
        self.assertEqual(self._col(acc_line, 'rate')['name'], '100.00%')
        total = self._col(acc_line, 'total_amount')['no_format']
        deductible = self._col(acc_line, 'deductible_amount')['no_format']
        self.assertAlmostEqual(total, 1000.0)
        self.assertEqual(deductible, total)
        total_line = [ln for ln in lines if ln['level'] == 0][0]
        self.assertEqual(
            self._col(total_line, 'deductible_amount')['no_format'],
            self._col(total_line, 'total_amount')['no_format'])

    def test_12_category_line_options_and_formatting(self):
        """F6.2: expanding a category line passes the options, monetary
        cells carry the company currency symbol and rate cells are
        strictly 2-decimal (e.g. '69.00%', '50.00%')."""
        second_account = self._create_account(
            'Test Gift Expense', 'FTST6601', 'expense',
            fiscal_category_id=self.category.id)
        self._make_rate(self.account, 69.0, date(2025, 6, 1))
        self._make_rate(second_account, 50.0, date(2025, 6, 1))
        self._make_aml(self.account, date(2026, 6, 15), debit=1000.0)
        self._make_aml(second_account, date(2026, 6, 15), debit=1000.0)
        options = self._period_options()
        self.handler._custom_options_initializer(self.report, options)
        self.assertTrue(options['show_currency_symbol'])
        lines = self.handler._dynamic_lines_generator(self.report, options)
        cat_line = lines[0]
        account_lines = self.handler._report_expand_unfoldable_line_category_line(
            self.report, options, cat_line['id'])
        self.assertEqual(len(account_lines), 2)
        currency = self.company.currency_id
        symbol = currency.symbol or currency.name
        # Accounts are sorted by code: FTST6600 (69%) then FTST6601 (50%).
        expected_rates = ('69.00%', '50.00%')
        for acc_line, expected in zip(
                account_lines, expected_rates, strict=True):
            self.assertEqual(
                self._col(acc_line, 'rate')['name'], expected)
            for label in ('total_amount', 'deductible_amount'):
                money_name = self._col(acc_line, label)['name']
                self.assertIn(symbol, money_name)
                self.assertTrue(
                    money_name.startswith(symbol)
                    or money_name.endswith(symbol))

    def test_13_open_general_ledger(self):
        """F6.3: the General Ledger caret action targets Complete's
        General Ledger report client action."""
        gl_action = self.env.ref(
            'account_reports.action_account_report_general_ledger')
        gl_report = self.env.ref('account_reports.general_ledger_report')
        options = self._period_options()
        action = self.handler.open_general_ledger(
            self.report, options, {'res_id': self.account.id})
        self.assertEqual(action['type'], 'ir.actions.client')
        self.assertEqual(action['tag'], 'account_report')
        self.assertEqual(action['name'], gl_action.name)
        self.assertEqual(action['params']['report_id'], gl_report.id)
        self.assertEqual(action['context']['report_id'], gl_report.id)
        self.assertEqual(
            action['context']['active_id'], self.account.id)
        self.assertEqual(
            action['context']['default_account_id'], self.account.id)
        self.assertEqual(
            action['params']['options']['filter_search_bar'],
            self.account.code)
        # Without a res_id the action still resolves to the GL report.
        action_noline = self.handler.open_general_ledger(
            self.report, options, {})
        self.assertEqual(action_noline['type'], 'ir.actions.client')
        self.assertEqual(
            action_noline['params']['options']['filter_search_bar'], '')