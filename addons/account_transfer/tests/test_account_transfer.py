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
        cls.transfer_model = cls.env['account.transfer.model'].create({
            'name': 'Test transfer model',
            'journal_id': cls.journal.id,
            'date_start': '2026-01-01',
            'frequency': 'month',
            'account_ids': [(6, 0, [cls.src_account_1.id, cls.src_account_2.id])],
            'line_ids': [
                (0, 0, {'account_id': cls.dest_account_1.id, 'percent': 35.0}),
                (0, 0, {'account_id': cls.dest_account_2.id, 'percent': 65.0}),
            ],
        })

    def _post_source_moves(self, model):
        """Create and post a source move for the given model."""
        move = self.env['account.move'].create({
            'journal_id': self.journal.id,
            'date': '2026-01-15',
            'ref': 'FILTERED',
            'line_ids': [
                (0, 0, {
                    'name': 'src 1',
                    'account_id': self.src_account_1.id,
                    'debit': 100.0,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': 'src 2',
                    'account_id': self.src_account_2.id,
                    'debit': 200.0,
                    'credit': 0.0,
                }),
                (0, 0, {
                    'name': 'counterpart',
                    'account_id': self.dest_account_1.id,
                    'debit': 0.0,
                    'credit': 300.0,
                }),
            ],
        })
        move.action_post()
        return move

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
        model = self.env['account.transfer.model'].create({
            'name': 'Bad percent model',
            'journal_id': self.journal.id,
            'date_start': '2026-01-01',
        })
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
        with self.assertRaises((psycopg2.IntegrityError, ValidationError)), self.env.cr.savepoint():
            self.env['account.transfer.model.line'].create({
                'transfer_model_id': self.transfer_model.id,
                'account_id': self.dest_account_1.id,
                'percent': 10.0,
            })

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

    def test_10_lifecycle_and_cron(self):
        """Enable/disable/archive lifecycle and the cron entry point."""
        self.transfer_model.action_enable()
        self.assertEqual(self.transfer_model.state, 'in_progress')
        self.transfer_model.action_disable()
        self.assertEqual(self.transfer_model.state, 'disabled')
        self.transfer_model.action_enable()
        # Cron runs without error on in-progress models.
        self.env['account.transfer.model'].action_cron_auto_transfer()
        self.transfer_model.action_archive()
        self.assertEqual(self.transfer_model.state, 'disabled')
        self.assertFalse(self.transfer_model.active)

    def test_11_determine_start_date(self):
        """Start date moves past the last posted transfer."""
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 1, 1))
        self._post_source_moves(self.transfer_model)
        self.transfer_model._create_or_update_move_for_period(
            date(2026, 1, 1), date(2026, 1, 31))
        move = self.transfer_model.move_ids
        move.action_post()
        self.assertEqual(
            self.transfer_model._determine_start_date(), date(2026, 2, 1))
        # Next monthly move date respects the frequency.
        self.assertEqual(
            self.transfer_model._get_next_move_date(date(2026, 2, 1)),
            date(2026, 2, 28))