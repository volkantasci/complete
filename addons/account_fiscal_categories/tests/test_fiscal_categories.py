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

    def _fetch_aml_totals(self, domain, options, col_group, date_scope):
        amls = self.env['account.move.line'].search(domain)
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
        cls.counterpart = cls.env['account.account'].create({
            'name': 'Fiscal Test Counterpart',
            'code': 'FTST1010',
            'account_type': 'asset_cash',
        })
        cls.category = cls.env['account.fiscal.category'].create({
            'name': 'Meal Expense',
            'code': 'MEAL',
        })
        cls.account = cls.env['account.account'].create({
            'name': 'Test Meals Expense',
            'code': 'FTST6600',
            'account_type': 'expense',
            'fiscal_category_id': cls.category.id,
        })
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
        Rate = self.env['account.account.fiscal.rate']
        Rate.create({
            'rate': 10.0,
            'date_from': today - timedelta(days=100),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        Rate.create({
            'rate': 30.0,
            'date_from': today - timedelta(days=10),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        # Future rate must be ignored.
        Rate.create({
            'rate': 99.0,
            'date_from': today + timedelta(days=10),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        self.assertAlmostEqual(self.account.current_rate, 30.0)
        # Account without rates -> 0.0
        plain_account = self.env['account.account'].create({
            'name': 'Plain Account',
            'code': 'FTST0000',
            'account_type': 'expense',
        })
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
        self.env['account.account.fiscal.rate'].create({
            'rate': 50.0,
            'date_from': date(2025, 1, 1),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        self._make_aml(self.account, date(2026, 6, 15), debit=1000.0)
        options = {
            'date_from': date(2026, 1, 1),
            'date_to': date(2026, 12, 31),
        }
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
        self.assertEqual(acc_line['caret_options'], 'account.account')
        self.assertAlmostEqual(
            self._col(acc_line, 'total_amount')['no_format'], 1000.0)
        self.assertAlmostEqual(
            self._col(acc_line, 'rate')['no_format'], 50.0)
        self.assertAlmostEqual(
            self._col(acc_line, 'deductible_amount')['no_format'], 500.0)
        # No multi-rate warning for single rate
        self.handler._custom_options_initializer(self.report, options)
        self.assertFalse(options['multi_rate_in_period'])
        warnings = self.handler._customize_warnings(self.report, options, [])
        self.assertFalse(warnings)

    def test_06_multi_rate_report(self):
        Rate = self.env['account.account.fiscal.rate']
        Rate.create({
            'rate': 25.0,
            'date_from': date(2025, 12, 1),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        Rate.create({
            'rate': 50.0,
            'date_from': date(2026, 7, 1),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        self._make_aml(self.account, date(2026, 3, 1), debit=1000.0)
        self._make_aml(self.account, date(2026, 9, 1), debit=2000.0)
        options = {
            'date_from': date(2026, 1, 1),
            'date_to': date(2026, 12, 31),
        }
        self.handler._custom_options_initializer(self.report, options)
        self.assertTrue(options['multi_rate_in_period'])
        self.assertIn(self.account.id, options['multi_rate_accounts'])

        # Warning
        warnings = self.handler._customize_warnings(self.report, options, [])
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
        self.assertEqual(first['caret_options'], 'account.account')
        self.assertAlmostEqual(
            self._col(first, 'total_amount')['no_format'], 1000.0)
        self.assertAlmostEqual(self._col(first, 'rate')['no_format'], 25.0)
        self.assertAlmostEqual(
            self._col(first, 'deductible_amount')['no_format'], 250.0)
        self.assertAlmostEqual(
            self._col(second, 'total_amount')['no_format'], 2000.0)
        self.assertAlmostEqual(self._col(second, 'rate')['no_format'], 50.0)
        self.assertAlmostEqual(
            self._col(second, 'deductible_amount')['no_format'], 1000.0)

    def test_07_open_multi_rate_accounts(self):
        self.env['account.account.fiscal.rate'].create({
            'rate': 25.0,
            'date_from': date(2025, 12, 1),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        self.env['account.account.fiscal.rate'].create({
            'rate': 50.0,
            'date_from': date(2026, 7, 1),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        options = {
            'date_from': date(2026, 1, 1),
            'date_to': date(2026, 12, 31),
        }
        self.handler._custom_options_initializer(self.report, options)
        action = self.handler.open_multi_rate_accounts(
            self.report, options, None)
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'account.account')
        self.assertEqual(
            action['domain'], [('id', 'in', [self.account.id])])

    def test_08_open_journal_items(self):
        self.env['account.account.fiscal.rate'].create({
            'rate': 25.0,
            'date_from': date(2026, 7, 1),
            'related_account_id': self.account.id,
            'company_id': self.company.id,
        })
        self._make_aml(self.account, date(2026, 3, 1), debit=1000.0)
        self._make_aml(self.account, date(2026, 9, 1), debit=2000.0)
        options = {
            'date_from': date(2026, 1, 1),
            'date_to': date(2026, 12, 31),
        }
        # With explicit slice dates.
        action = self.handler.open_journal_items(self.report, options, {
            'res_id': self.account.id,
            'date_from': date(2026, 7, 1),
            'date_to': date(2026, 12, 31),
        })
        self.assertEqual(action['type'], 'ir.actions.act_window')
        self.assertEqual(action['res_model'], 'account.move.line')
        amls = self.env['account.move.line'].search(action['domain'])
        self.assertEqual(len(amls), 1)
        self.assertAlmostEqual(sum(amls.mapped('debit')), 2000.0)
        # Without slice dates -> full options period.
        action2 = self.handler.open_journal_items(
            self.report, options, {'res_id': self.account.id})
        amls2 = self.env['account.move.line'].search(action2['domain'])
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