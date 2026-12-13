# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

import psycopg2
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAccountTransfer(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'general'),
            ('company_id', '=', cls.env.company.id),
        ], limit=1)
        cls.src_account_1 = cls.env['account.account'].create({
            'name': 'Transfer Source 1',
            'code': 'ATF-SRC1',
            'account_type': 'expense_direct_cost',
            'reconcile': True,
        })
        cls.src_account_2 = cls.env['account.account'].create({
            'name': 'Transfer Source 2',
            'code': 'ATF-SRC2',
            'account_type': 'expense_direct_cost',
            'reconcile': True,
        })
        cls.dest_account_1 = cls.env['account.account'].create({
            'name': 'Transfer Dest 1',
            'code': 'ATF-DEST1',
            'account_type': 'expense_direct_cost',
        })
        cls.dest_account_2 = cls.env['account.account'].create({
            'name': 'Transfer Dest 2',
            'code': 'ATF-DEST2',
            'account_type': 'expense_direct_cost',
        })
        cls.transfer_model = cls._create_transfer_model(
            'Test transfer model',
            source_accounts=(cls.src_account_1, cls.src_account_2),
            dest_lines=(
                (cls.dest_account_1, 35.0),
                (cls.dest_account_2, 65.0),
            ),
        )

    @classmethod
    def _create_transfer_model(
        cls, name, source_accounts=(), dest_lines=(), **extra_vals
    ):
        """Create a transfer model with the standard test setup."""
        vals = {
            'name': name,
            'journal_id': cls.journal.id,
            'date_start': '2026-01-01',
            'frequency': 'month',
            'account_ids': [(6, 0, [acc.id for acc in source_accounts])],
            'line_ids': [
                (0, 0, {'account_id': acc.id, 'percent': percent})
                for acc, percent in dest_lines
            ],
        }
        vals.update(extra_vals)
        return cls.env['account.transfer.model'].create(vals)

    def _post_source_move(self, move_date, debit_1=100.0, debit_2=200.0, ref='FILTERED'):
        """Create and post a source move on the given date."""
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'date': move_date,
            'ref': ref,
            'line_ids': [
                (0, 0, {
                    'name': 'src 1',
                    'account_id': self.src_account_1.id,
                    'debit': debit_1,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': 'src 2',
                    'account_id': self.src_account_2.id,
                    'debit': debit_2,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': 'counterpart',
                    'account_id': self.dest_account_1.id,
                    'debit': 0.0,
                    'credit': debit_1 + debit_2,
                }),
            ],
        })
        move.action_post()
        return move

    def _post_source_moves(self, model):
        """Create and post a January source move for the given model."""
        return self._post_source_move('2026-01-15')

    def test_01_split_35_65_exact_balance(self):
        """The generated draft move splits 35/65 and stays balanced."""
        self._post_source_moves(self.transfer_model)
        move = self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        self.assertTrue(move)
        self.assertEqual(move.state, 'draft')
        self.assertEqual(
            move.ref, 'Test transfer model: 2026-01-01 --> 2026-01-31')
        self.assertEqual(move.transfer_model_id, self.transfer_model)
        lines = move.line_ids
        total_debit = sum(lines.mapped('debit'))
        total_credit = sum(lines.mapped('credit'))
        self.assertAlmostEqual(total_debit, total_credit, places=2)
        # Total transferred is 300 (sum of source nets).
        self.assertAlmostEqual(total_debit, 300.0, places=2)
        dest_1 = lines.filtered(lambda ln: ln.account_id == self.dest_account_1)
        dest_2 = lines.filtered(lambda ln: ln.account_id == self.dest_account_2)
        self.assertAlmostEqual(
            sum(dest_1.mapped('debit')) - sum(dest_1.mapped('credit')),
            105.0, places=2)  # 35% of 300
        self.assertAlmostEqual(
            sum(dest_2.mapped('debit')) - sum(dest_2.mapped('credit')),
            195.0, places=2)  # 65% of 300
        # Source lines are reversed.
        src_1 = lines.filtered(lambda ln: ln.account_id == self.src_account_1)
        self.assertAlmostEqual(sum(src_1.mapped('credit')), 100.0, places=2)
        src_2 = lines.filtered(lambda ln: ln.account_id == self.src_account_2)
        self.assertAlmostEqual(sum(src_2.mapped('credit')), 200.0, places=2)

    def test_02_conditions_domain_filter(self):
        """The conditions domain filters source lines."""
        model = self.transfer_model.copy()
        self._post_source_moves(model)
        model.conditions = "[('ref', '=', 'FILTERED')]"
        # Post a second source move that should be excluded by the condition.
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'date': '2026-01-20',
            'ref': 'OTHER',
            'line_ids': [
                (0, 0, {
                    'name': 'src 1',
                    'account_id': self.src_account_1.id,
                    'debit': 500.0,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': 'counterpart',
                    'account_id': self.dest_account_2.id,
                    'debit': 0.0,
                    'credit': 500.0,
                }),
            ],
        })
        move.action_post()
        transfer_move = model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        lines = transfer_move.line_ids
        src_1 = lines.filtered(lambda ln: ln.account_id == self.src_account_1)
        # Only the 100 from the first move is included, not the 500.
        self.assertAlmostEqual(sum(src_1.mapped('credit')), 100.0, places=2)

    def test_03_idempotent_draft_update(self):
        """Recomputing a period updates the existing draft move."""
        self._post_source_moves(self.transfer_model)
        move = self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        line_count = len(move.line_ids)
        move_again = self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(move_again, move)
        self.assertEqual(len(move.line_ids), line_count)
        self.assertEqual(
            len(self.transfer_model.move_ids), 1)

    def test_04_posted_move_protection(self):
        """A posted transfer move is never touched."""
        self._post_source_moves(self.transfer_model)
        move = self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        move.action_post()
        line_count = len(move.line_ids)
        move_again = self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(move_again, move)
        self.assertEqual(len(move.line_ids), line_count)

    def test_05_percent_constraint(self):
        """The sum of the rates must be > 0 and <= 100."""
        model = self._create_transfer_model('Bad percent model')
        with self.assertRaises(ValidationError):
            model.line_ids = [(0, 0, {
                'account_id': self.dest_account_1.id, 'percent': 150.0})]
        with self.assertRaises(ValidationError):
            model.line_ids = [(0, 0, {
                'account_id': self.dest_account_1.id, 'percent': 0.0})]
        # 100% is valid.
        model.line_ids = [(0, 0, {
            'account_id': self.dest_account_1.id, 'percent': 100.0})]
        self.assertAlmostEqual(model.total_percent, 100.0)

    def test_06_unique_account_constraint(self):
        """Each destination account can appear only once."""
        vals = {
            'transfer_model_id': self.transfer_model.id,
            'account_id': self.dest_account_1.id,
            'percent': 10.0,
        }
        with self.assertRaises((psycopg2.IntegrityError, ValidationError)):
            with self.env.cr.savepoint():
                self.env['account.transfer.model.line'].create(vals)

    def test_07_tax_on_transfer_line(self):
        """Taxes are forbidden on transfer move lines."""
        self._post_source_moves(self.transfer_model)
        move = self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        tax = self.env['account.tax'].search([], limit=1)
        if not tax:
            self.skipTest('No tax available in the chart of accounts.')
        line = move.line_ids[0]
        with self.assertRaises(UserError):
            line.tax_ids = [(6, 0, [tax.id])]

    def test_08_unlink_guard(self):
        """A transfer model with transfers cannot be deleted."""
        self._post_source_moves(self.transfer_model)
        self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        with self.assertRaises(UserError):
            self.transfer_model.unlink()

    def test_09_deep_copy(self):
        """copy() duplicates accounts and lines, disabled by default."""
        copied = self.transfer_model.copy()
        self.assertEqual(copied.state, 'disabled')
        self.assertEqual(
            set(copied.account_ids.ids),
            set(self.transfer_model.account_ids.ids))
        self.assertEqual(len(copied.line_ids), len(self.transfer_model.line_ids))
        for line in copied.line_ids:
            self.assertEqual(line.transfer_model_id, copied)
            self.assertNotIn(
                line, self.transfer_model.line_ids)

    def _assert_state(self, model, state):
        self.assertEqual(model.state, state)

    def test_10_lifecycle_and_cron(self):
        """Enable/disable/archive lifecycle and the cron entry point."""
        model = self.transfer_model
        model.action_enable()
        self._assert_state(model, 'in_progress')
        model.action_disable()
        self._assert_state(model, 'disabled')
        model.action_enable()
        # Cron runs without error on in-progress models.
        self.env['account.transfer.model'].action_cron_auto_transfer()
        model.action_archive()
        self._assert_state(model, 'disabled')
        self.assertFalse(model.active)

    def test_11_determine_start_date(self):
        """The start date is floored by the company lock dates (F7.1)."""
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 1, 1))
        # Posted transfers no longer move the start date: posted and locked
        # periods are skipped when the transfers are computed instead.
        self._post_source_moves(self.transfer_model)
        self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        self.transfer_model.move_ids.action_post()
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 1, 1))
        company = self.env.company
        company.fiscalyear_lock_date = date(2026, 6, 15)
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 6, 1))
        company.hard_lock_date = date(2026, 3, 31)
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 6, 1))
        company.hard_lock_date = date(2026, 9, 30)
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 9, 1))
        # Next monthly move date respects the frequency.
        self.assertEqual(
            self.transfer_model._get_next_move_date(date(2026, 2, 1)),
            date(2026, 2, 28))

    def test_12_lock_dates_skip_locked_periods(self):
        """F7.1: locked periods are never created or modified."""
        model = self._create_transfer_model(
            'Lock date model',
            source_accounts=(self.src_account_1, self.src_account_2),
            dest_lines=((self.dest_account_1, 100.0),),
        )
        self._post_source_move('2026-01-15')
        self._post_source_move('2026-05-10')
        self._post_source_move('2026-07-10')
        self.env.company.fiscalyear_lock_date = date(2026, 6, 15)
        model.action_perform_auto_transfer(date=date(2026, 7, 31))
        # Only the July period (after the lock month) produced a transfer.
        self.assertEqual(len(model.move_ids), 1)
        self.assertEqual(model.move_ids.date, date(2026, 7, 31))
        self.assertEqual(
            model.move_ids.ref, 'Lock date model: 2026-07-01 --> 2026-07-31')
        # A direct call for a locked period (May) creates nothing either.
        locked_move = model._create_or_update_move_for_period(
            date(2026, 5, 1), date(2026, 5, 31))
        self.assertFalse(locked_move)
        self.assertEqual(len(model.move_ids), 1)

    def test_13_active_open_period(self):
        """F7.2: the open period containing the given date is computed."""
        model = self._create_transfer_model(
            'Open period model',
            source_accounts=(self.src_account_1, self.src_account_2),
            dest_lines=((self.dest_account_1, 100.0),),
        )
        self._post_source_move('2026-12-10')
        model.action_perform_auto_transfer(date=date(2026, 12, 13))
        self.assertEqual(len(model.move_ids), 1)
        self.assertEqual(model.move_ids.date, date(2026, 12, 31))
        self.assertEqual(
            model.move_ids.ref,
            'Open period model: 2026-12-01 --> 2026-12-31')
        # Once posted, recomputing the same open period changes nothing.
        model.move_ids.action_post()
        model.action_perform_auto_transfer(date=date(2026, 12, 13))
        self.assertEqual(len(model.move_ids), 1)
        self.assertEqual(model.move_ids.state, 'posted')

    def test_14_dest_line_requires_account(self):
        """F7.3: destination lines must have a destination account."""
        model = self._create_transfer_model('Account required model')
        with self.assertRaises(ValidationError):
            self.env['account.transfer.model.line'].create({
                'transfer_model_id': model.id,
                'percent': 50.0,
            })
        with self.assertRaises(ValidationError):
            model.line_ids = [(0, 0, {'percent': 50.0})]