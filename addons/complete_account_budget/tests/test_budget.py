# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAccountBudget(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.env.user.group_ids |= cls.env.ref('account.group_account_manager')
        cls.env.user.group_ids |= cls.env.ref('analytic.group_analytic_accounting')
        cls.env.user.group_ids |= cls.env.ref('purchase.group_purchase_manager')
        plan = cls.env['account.analytic.plan'].search([('parent_id', '=', False)], limit=1)
        cls.plan = plan
        cls.analytic_account = cls.env['account.analytic.account'].create({
            'name': 'Marketing Campaign',
            'plan_id': plan.id,
            'company_id': cls.company.id,
        })
        cls.other_account = cls.env['account.analytic.account'].create({
            'name': 'Other Project',
            'plan_id': plan.id,
            'company_id': cls.company.id,
        })
        cls.expense_account = cls.env['account.account'].search([
            ('account_type', '=', 'expense'),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        if not cls.expense_account:
            cls.expense_account = cls.env['account.account'].create({
                'name': 'Budget Expense',
                'code': '699001',
                'account_type': 'expense',
                'company_ids': [Command.set(cls.company.ids)],
            })
        cls.today = date.today()
        cls.date_from = cls.today.replace(day=1)
        cls.date_to = cls.date_from + timedelta(days=60)
        cls.journal = cls.env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', '=', 'general')], limit=1
        )
        cls.partner = cls.env['res.partner'].create({'name': 'Budget Vendor'})
        cls.product = cls.env['product.product'].create({
            'name': 'Budget Service',
            'type': 'service',
            'purchase_ok': True,
        })
        cls.liability_account = cls.env['account.account'].search([
            ('account_type', 'in', ('liability_current', 'liability_payable', 'asset_current')),
            ('company_ids', 'in', cls.company.id),
        ], limit=1)
        if not cls.liability_account:
            cls.liability_account = cls.env['account.account'].create({
                'name': 'Budget Payable',
                'code': '399001',
                'account_type': 'liability_current',
                'company_ids': [Command.set(cls.company.ids)],
            })
        cls.budget = cls._make_budget(planned=1000.0)

    @classmethod
    def _make_budget(cls, planned=1000.0, open_budget=True):
        budget = cls.env['complete.account.budget'].create({
            'name': 'Marketing Budget',
            'plan_id': cls.plan.id,
            'company_id': cls.company.id,
            'date_from': cls.date_from,
            'date_to': cls.date_to,
            'line_ids': [Command.create({
                'analytic_account_id': cls.analytic_account.id,
                'planned_amount': planned,
            })],
        })
        if open_budget:
            budget.action_open()
        return budget

    def _post_expense_move(self, amount, analytic_account=None, post=True):
        analytic_account = analytic_account or self.analytic_account
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'date': self.today,
            'journal_id': self.journal.id,
            'line_ids': [
                Command.create({
                    'account_id': self.expense_account.id,
                    'name': 'Budget expense',
                    'debit': amount,
                    'credit': 0.0,
                    'analytic_distribution': {str(analytic_account.id): 100.0},
                }),
                Command.create({
                    'account_id': self.liability_account.id,
                    'name': 'Budget expense balancing',
                    'debit': 0.0,
                    'credit': amount,
                }),
            ],
        })
        if post:
            move.action_post()
        return move

    def _make_po(self, amount, analytic_account=None, confirm=True):
        analytic_account = analytic_account or self.analytic_account
        order = self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'company_id': self.company.id,
            'order_line': [Command.create({
                'product_id': self.product.id,
                'name': 'Budget service',
                'product_qty': 1.0,
                'price_unit': amount,
                'tax_ids': [Command.clear()],
                'analytic_distribution': {str(analytic_account.id): 100.0},
            })],
        })
        if confirm:
            order.button_confirm()
        return order

    def test_01_workflow_open_done_cancel_and_delete_guards(self):
        budget = self._make_budget(planned=500.0, open_budget=False)
        self.assertEqual(budget.state, 'draft')
        self.assertFalse(budget.is_above_budget)
        budget.action_open()
        self.assertEqual(budget.state, 'open')
        with self.assertRaises(UserError):
            budget.unlink()
        with self.assertRaises(UserError):
            budget.write({'name': 'Renamed'})
        budget.action_done()
        self.assertEqual(budget.state, 'done')
        with self.assertRaises(UserError):
            budget.action_cancel()
        cancelled = self._make_budget(planned=200.0, open_budget=False)
        cancelled.action_cancel()
        self.assertEqual(cancelled.state, 'cancel')
        cancelled.unlink()

    def test_02_revision_copies_lines_and_locks_original(self):
        action = self.budget.action_revise()
        self.assertEqual(self.budget.state, 'revised')
        revised = self.budget.revised_budget_ids
        self.assertEqual(len(revised), 1)
        self.assertEqual(action['res_model'], 'complete.account.budget')
        self.assertEqual(revised.revision_of_id, self.budget)
        self.assertEqual(revised.state, 'draft')
        self.assertEqual(
            revised.line_ids.analytic_account_id,
            self.budget.line_ids.analytic_account_id,
        )
        self.assertEqual(revised.line_ids.planned_amount, 1000.0)
        with self.assertRaises(UserError):
            self.budget.action_revise()

    def test_03_achieved_from_posted_analytic_lines(self):
        self.budget.line_ids.invalidate_recordset()
        self.budget.invalidate_recordset()
        self.assertAlmostEqual(self.budget.achieved_amount, 0.0, places=2)
        draft_move = self._post_expense_move(300.0, post=False)
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.achieved_amount, 0.0, places=2)
        draft_move.action_post()
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        # Expense move analytic lines are negative: posting reduces the budget actual.
        self.assertAlmostEqual(self.budget.achieved_amount, -300.0, places=2)
        self.assertAlmostEqual(self.budget.line_ids[0].achieved_amount, -300.0, places=2)
        self.assertAlmostEqual(self.budget.line_ids[0].variance_amount, 1300.0, places=2)
        self.assertFalse(self.budget.is_above_budget)
        other_move = self._post_expense_move(50.0, analytic_account=self.other_account)
        self.assertTrue(other_move)
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.achieved_amount, -300.0, places=2)

    def test_04_committed_from_confirmed_purchase_orders(self):
        draft_po = self._make_po(400.0, confirm=False)
        self.assertEqual(draft_po.state, 'draft')
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 0.0, places=2)
        draft_po.button_confirm()
        self.assertEqual(draft_po.state, 'purchase')
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 400.0, places=2)
        self.assertAlmostEqual(draft_po.budget_commitment, 400.0, places=2)
        self.assertTrue(draft_po.has_budget)
        other_po = self._make_po(900.0, analytic_account=self.other_account)
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 400.0, places=2)
        other_po.button_cancel()
        self.budget.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 400.0, places=2)

    def test_05_over_budget_flag_flips(self):
        po = self._make_po(600.0)
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 600.0, places=2)
        self.assertFalse(self.budget.is_above_budget)
        self.assertFalse(self.budget.line_ids[0].is_above_budget)
        self.assertFalse(po.is_above_budget)
        po2 = self._make_po(500.0)
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        po.invalidate_recordset()
        po2.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 1100.0, places=2)
        self.assertTrue(self.budget.is_above_budget)
        self.assertTrue(self.budget.line_ids[0].is_above_budget)
        self.assertTrue(po.is_above_budget)
        self.assertTrue(po2.is_above_budget)
        po.button_cancel()
        po2.button_cancel()
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(self.budget.committed_amount, 0.0, places=2)
        self.assertFalse(self.budget.is_above_budget)

    def test_06_report_refresh_and_rows(self):
        Report = self.env['complete.account.budget.report']
        Report.refresh_report(company_ids=[self.company.id])
        rows = Report.search([('budget_id', '=', self.budget.id)])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows.analytic_account_id, self.analytic_account)
        self.assertAlmostEqual(rows.planned_amount, 1000.0, places=2)
        self.assertEqual(rows.state, 'open')
        groups = Report._read_group(
            [('company_id', '=', self.company.id)],
            ['analytic_account_id'],
            ['planned_amount:sum', 'achieved_amount:sum', 'committed_amount:sum'],
        )
        self.assertTrue(groups)
        self.budget.action_done()
        self.budget.invalidate_recordset()
        self.budget.line_ids.invalidate_recordset()
        Report.refresh_report(company_ids=[self.company.id])
        rows = Report.search([('budget_id', '=', self.budget.id)])
        self.assertEqual(rows.state, 'done')

    def test_07_access_groups_and_report_menu(self):
        invoicing = self.env['res.users'].create({
            'name': 'Budget Invoicing',
            'login': 'budget_invoicing',
            'group_ids': [Command.set([
                self.env.ref('account.group_account_invoice').id,
                self.env.ref('analytic.group_analytic_accounting').id,
                self.env.ref('base.group_user').id,
            ])],
            'company_ids': [Command.set(self.company.ids)],
            'company_id': self.company.id,
        })
        readonly = self.env['res.users'].create({
            'name': 'Budget Readonly',
            'login': 'budget_readonly',
            'group_ids': [Command.set([
                self.env.ref('account.group_account_readonly').id,
                self.env.ref('analytic.group_analytic_accounting').id,
                self.env.ref('base.group_user').id,
            ])],
            'company_ids': [Command.set(self.company.ids)],
            'company_id': self.company.id,
        })
        budget = (
            self.env['complete.account.budget']
            .with_user(invoicing)
            .search([('id', '=', self.budget.id)])
        )
        self.assertEqual(len(budget), 1)
        with self.assertRaises((AccessError, UserError)):
            budget.with_user(readonly).write({'name': 'Denied'})
        report = self.env.ref('complete_account_budget.action_account_budget_report')
        self.assertEqual(report.res_model, 'complete.account.budget.report')
        self.assertIn('pivot', report.view_mode)
        self.assertIn('graph', report.view_mode)
        menu = self.env.ref('complete_account_budget.menu_account_budget_report')
        self.assertEqual(menu.action, report)
        action = self.budget.with_user(invoicing).action_view_revisions()
        self.assertEqual(action['res_model'], 'complete.account.budget')

    def test_08_po_budget_button_action(self):
        po = self._make_po(250.0)
        action = po.action_open_budget_report()
        self.assertEqual(action['res_model'], 'complete.account.budget.report')
        self.assertEqual(
            action['domain'],
            [('analytic_account_id', 'in', self.analytic_account.ids)],
        )

    def test_09_plan_and_account_validation(self):
        with self.assertRaises(UserError):
            self.budget.line_ids[0].write({'planned_amount': 1.0})
        draft = self._make_budget(planned=10.0, open_budget=False)
        with self.assertRaises(ValidationError):
            self.env['complete.account.budget.line'].create({
                'budget_id': draft.id,
                'analytic_account_id': self.analytic_account.id,
                'planned_amount': 5.0,
                'note': 'duplicate check',
            })

    def test_10_domain_validation_and_zero_lines(self):
        with self.assertRaises(ValidationError):
            self.env['complete.account.budget'].create({
                'name': 'Bad Dates',
                'plan_id': self.plan.id,
                'company_id': self.company.id,
                'date_from': self.date_to,
                'date_to': self.date_from,
            })
        empty_draft = self.env['complete.account.budget'].create({
            'name': 'Empty Draft',
            'plan_id': self.plan.id,
            'company_id': self.company.id,
            'date_from': self.date_from,
            'date_to': self.date_to,
        })
        with self.assertRaises(UserError):
            empty_draft.action_open()

    def test_11_negative_plan_signed_commitment(self):
        # Use the second analytic account so the setUpClass positive budget does not
        # also match the same POs (a PO line contributes to every matching budget).
        budget = self.env['complete.account.budget'].create({
            'name': 'Cost Savings Budget',
            'plan_id': self.plan.id,
            'company_id': self.company.id,
            'date_from': self.date_from,
            'date_to': self.date_to,
            'line_ids': [Command.create({
                'analytic_account_id': self.other_account.id,
                'planned_amount': -1000.0,
            })],
        })
        budget.action_open()
        self.assertEqual(budget.state, 'open')
        move = self._post_expense_move(300.0, analytic_account=self.other_account)
        self.assertTrue(move)
        budget.invalidate_recordset()
        budget.line_ids.invalidate_recordset()
        self.assertAlmostEqual(budget.achieved_amount, -300.0, places=2)
        self.assertAlmostEqual(budget.committed_amount, 0.0, places=2)
        self.assertFalse(budget.is_above_budget)
        po1 = self._make_po(600.0, analytic_account=self.other_account)
        budget.invalidate_recordset()
        budget.line_ids.invalidate_recordset()
        po1.invalidate_recordset()
        po1.order_line.invalidate_recordset()
        self.assertAlmostEqual(budget.committed_amount, -600.0, places=2)
        self.assertAlmostEqual(budget.line_ids[0].committed_amount, -600.0, places=2)
        self.assertAlmostEqual(budget.total_amount, -900.0, places=2)
        self.assertAlmostEqual(budget.variance_amount, -100.0, places=2)
        self.assertAlmostEqual(po1.budget_commitment, -600.0, places=2)
        self.assertAlmostEqual(po1.order_line[0].budget_commitment, -600.0, places=2)
        self.assertFalse(budget.is_above_budget)
        self.assertFalse(budget.line_ids[0].is_above_budget)
        self.assertFalse(po1.is_above_budget)
        po2 = self._make_po(500.0, analytic_account=self.other_account)
        budget.invalidate_recordset()
        budget.line_ids.invalidate_recordset()
        po1.invalidate_recordset()
        po2.invalidate_recordset()
        po1.order_line.invalidate_recordset(['budget_commitment', 'is_above_budget'])
        po2.order_line.invalidate_recordset(['budget_commitment', 'is_above_budget'])
        self.assertAlmostEqual(budget.committed_amount, -1100.0, places=2)
        self.assertAlmostEqual(budget.total_amount, -1400.0, places=2)
        self.assertAlmostEqual(budget.variance_amount, 400.0, places=2)
        self.assertTrue(budget.is_above_budget)
        self.assertTrue(budget.line_ids[0].is_above_budget)
        self.assertAlmostEqual(po1.budget_commitment, -600.0, places=2)
        self.assertAlmostEqual(po2.budget_commitment, -500.0, places=2)
        self.assertAlmostEqual(po1.order_line[0].budget_commitment, -600.0, places=2)
        self.assertTrue(po1.is_above_budget)
        self.assertTrue(po2.is_above_budget)
        Report = self.env['complete.account.budget.report']
        Report.refresh_report(company_ids=[self.company.id])
        row = Report.search([('budget_id', '=', budget.id)])
        self.assertEqual(len(row), 1)
        self.assertAlmostEqual(row.planned_amount, -1000.0, places=2)
        self.assertAlmostEqual(row.achieved_amount, -300.0, places=2)
        self.assertAlmostEqual(row.committed_amount, -1100.0, places=2)
        self.assertAlmostEqual(row.total_amount, -1400.0, places=2)
        self.assertTrue(row.is_above_budget)
        po1.button_cancel()
        po2.button_cancel()
        budget.invalidate_recordset()
        budget.line_ids.invalidate_recordset()
        po1.invalidate_recordset()
        po2.invalidate_recordset()
        po1.order_line.invalidate_recordset(['budget_commitment', 'is_above_budget'])
        po2.order_line.invalidate_recordset(['budget_commitment', 'is_above_budget'])
        self.assertAlmostEqual(budget.committed_amount, 0.0, places=2)
        self.assertAlmostEqual(budget.total_amount, -300.0, places=2)
        self.assertFalse(budget.is_above_budget)
        self.assertFalse(budget.line_ids[0].is_above_budget)
        self.assertFalse(po1.is_above_budget)
        self.assertAlmostEqual(po1.budget_commitment, 0.0, places=2)
        Report.refresh_report(company_ids=[self.company.id])
        row = Report.search([('budget_id', '=', budget.id)])
        self.assertAlmostEqual(row.committed_amount, 0.0, places=2)
        self.assertFalse(row.is_above_budget)
