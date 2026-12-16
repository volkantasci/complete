# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPayrollAccount(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.expense_account = cls._new_account(
            "500000", "Test Salary Expense", "expense_direct_cost"
        )
        cls.payable_account = cls._new_account(
            "210100",
            "Test Net Salaries Payable",
            "liability_payable",
            reconcile=True,
        )
        cls.tax_account = cls._new_account(
            "360000",
            "Test Income Tax Payable",
            "liability_payable",
            reconcile=True,
        )
        cls.adjustment_account = cls._new_account(
            "696900", "Test Payroll Adjustment", "expense"
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Test Salaries",
                "code": "TSLR",
                "type": "general",
                "company_id": cls.company.id,
                "default_account_id": cls.adjustment_account.id,
            }
        )
        structure_type_model = cls.env["hr.payroll.structure.type"]
        cls.pay_structure_type = structure_type_model.create(
            {"name": "Test Pay Structure Type"}
        )
        structure_model = cls.env["hr.payroll.structure"]
        cls.pay_structure = structure_model.create(
            {
                "name": "Test Pay Structure",
                'type_id': cls.pay_structure_type.id,
                "journal_id": cls.journal.id,
            }
        )
        cls.pay_structure_type.write({"default_struct_id": cls.pay_structure.id})
        cls._create_rules()
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Test Payroll Employee",
                "company_id": cls.company.id,
            }
        )

    @classmethod
    def _new_account(cls, code, name, account_type, reconcile=False):
        account_model = (
            cls.env["account.account"].sudo().with_company(cls.company)
        )
        found = account_model.search(
            [("code", "=", code), ("company_ids", "in", cls.company.ids)],
            limit=1,
        )
        if found:
            return found
        return account_model.create(
            {
                "code": code,
                "name": name,
                "account_type": account_type,
                "reconcile": reconcile,
            }
        )

    @classmethod
    def _rule_defaults(cls):
        gross_category = cls.env.ref(
            "hr_payroll.GROSS", raise_if_not_found=False
        )
        categories = (
            [Command.set([gross_category.id])] if gross_category else []
        )
        return {
            "struct_ids": [Command.set([cls.pay_structure.id])],
            "category_ids": categories,
            "amount_select": "fix",
        }

    @classmethod
    def _create_rules(cls):
        shared = cls._rule_defaults()
        cls.rule_gross = cls.env["hr.salary.rule"].create(
            {
                **shared,
                "name": "Test Gross",
                "code": "TEST_GROSS",
                "sequence": 10,
                "amount_fix": 1000.0,
                "account_debit": cls.expense_account.id,
            }
        )
        cls.rule_tax = cls.env["hr.salary.rule"].create(
            {
                **shared,
                "name": "Test Withheld Tax",
                "code": "TEST_TAX",
                "sequence": 20,
                "amount_fix": -200.0,
                "account_debit": cls.tax_account.id,
            }
        )
        cls.rule_net = cls.env["hr.salary.rule"].create(
            {
                **shared,
                "name": "Test Net Payable",
                "code": "TEST_NET",
                "sequence": 30,
                "amount_fix": 800.0,
                "account_credit": cls.payable_account.id,
            }
        )

    def _make_version(self):
        version = self.employee.version_ids[:1]
        if not version:
            version = self.env["hr.version"].create(
                {
                    "name": "Test Version",
                    'employee_id': self.employee.id,
                    "company_id": self.company.id,
                }
            )
        version.write(
            {
                "date_version": date(2025, 1, 1),
                "wage": 1000.0,
                "structure_type_id": self.pay_structure_type.id,
            }
        )
        return version

    def _create_payslip(self, date_from, date_to, run=None):
        vals = {
            'employee_id': self.employee.id,
            "date_from": date_from,
            "date_to": date_to,
            "company_id": self.company.id,
        }
        if run:
            vals["payslip_run_id"] = run.id
        self._make_version()
        slip = self.env["hr.payslip"].create(vals)
        slip.compute_sheet()
        return slip

    def _line_signature(self, lines):
        pairs = []
        for line in lines:
            pairs.append(
                (
                    line.account_id.id,
                    round(line.debit, 2),
                    round(line.credit, 2),
                )
            )
        return sorted(pairs)

    def _add_balancing_rule(self, code, amount):
        return self.env["hr.salary.rule"].create(
            {
                **self._rule_defaults(),
                "name": f"Extra {code}",
                "code": code,
                "sequence": 25,
                "amount_fix": amount,
                "account_debit": self.expense_account.id,
            }
        )

    def test_preview_matches_generated_entry(self):
        """The preview modal mirrors the exact balanced entry lines."""
        slip = self._create_payslip(date(2025, 1, 1), date(2025, 1, 31))
        action = slip.action_preview_account_move()
        context = dict(action.get("context") or {})
        wizard = (
            self.env["mock.account.move.wizard"]
            .with_context(context)
            .create({})
        )
        self.assertTrue(wizard.line_ids)
        preview_debit = wizard.total_debit
        preview_credit = wizard.total_credit
        self.assertAlmostEqual(preview_debit, preview_credit, places=2)
        self.assertFalse(slip.move_id)
        slip.action_payslip_done()
        self.assertTrue(slip.move_id)
        preview_lines = self._line_signature(wizard.line_ids)
        posted_lines = self._line_signature(slip.move_id.line_ids)
        self.assertEqual(preview_lines, posted_lines)

    def test_individual_entry_on_direct_validation(self):
        self.company.write({'batch_payroll_move_lines': False})
        slip = self._create_payslip(date(2025, 1, 1), date(2025, 1, 31))
        slip.action_payslip_done()
        self.assertTrue(slip.move_id)
        self.assertEqual(slip.move_id.journal_id, self.journal)
        self.assertEqual(slip.move_state, "draft")
        slip.action_payslip_cancel()
        self.assertFalse(slip.move_id)

    def test_batch_run_consolidates_journal_entries(self):
        self.company.write({'batch_payroll_move_lines': True})
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Test Batch Pay Run",
                "date_start": date(2025, 2, 1),
                "date_end": date(2025, 2, 28),
                "structure_id": self.pay_structure.id,
                "company_id": self.company.id,
            }
        )
        slip = self._create_payslip(
            date(2025, 2, 1), date(2025, 2, 28), run=run
        )
        run.action_validate()
        self.assertTrue(run.move_id)
        self.assertEqual(slip.move_id, run.move_id)
        merged = run.move_id.line_ids.filtered(
            lambda line: line.account_id == self.expense_account
        )
        self.assertEqual(len(merged), 1)

    def test_cancel_posted_move_raises(self):
        slip = self._create_payslip(date(2025, 1, 1), date(2025, 1, 31))
        slip.action_payslip_done()
        slip.move_id.action_post()
        with self.assertRaises(UserError):
            slip.action_payslip_cancel()

    def test_journal_used_by_structure_cannot_be_deleted(self):
        with self.assertRaises(UserError):
            self.journal.unlink()

    def test_missing_journal_raises_clear_error(self):
        self.pay_structure.journal_id = False
        slip = self._create_payslip(date(2025, 3, 1), date(2025, 3, 31))
        with self.assertRaises(UserError):
            slip._get_account_move_vals()

    def test_balancing_line_credits_excess_debits(self):
        self._add_balancing_rule("TEST_EXCESS_DEBIT", 250.0)
        slip = self._create_payslip(date(2025, 4, 1), date(2025, 4, 30))
        slip.action_payslip_done()
        move = slip.move_id
        self.assertTrue(move)
        debit_total = round(sum(move.line_ids.mapped("debit")), 2)
        credit_total = round(sum(move.line_ids.mapped("credit")), 2)
        self.assertAlmostEqual(debit_total, credit_total, places=2)
        adjustment = move.line_ids.filtered(
            lambda line: line.account_id == self.adjustment_account
        )
        self.assertEqual(len(adjustment), 1)
        self.assertAlmostEqual(sum(adjustment.mapped("debit")), 0.0, places=2)
        self.assertAlmostEqual(
            sum(adjustment.mapped("credit")), 250.0, places=2
        )
        move.action_post()
        self.assertEqual(move.state, "posted")

    def test_balancing_line_debits_excess_credits(self):
        self._add_balancing_rule("TEST_EXCESS_CREDIT", -150.0)
        slip = self._create_payslip(date(2025, 5, 1), date(2025, 5, 31))
        slip.action_payslip_done()
        move = slip.move_id
        self.assertTrue(move)
        debit_total = round(sum(move.line_ids.mapped("debit")), 2)
        credit_total = round(sum(move.line_ids.mapped("credit")), 2)
        self.assertAlmostEqual(debit_total, credit_total, places=2)
        adjustment = move.line_ids.filtered(
            lambda line: line.account_id == self.adjustment_account
        )
        self.assertEqual(len(adjustment), 1)
        self.assertAlmostEqual(
            sum(adjustment.mapped("debit")), 150.0, places=2
        )
        self.assertAlmostEqual(sum(adjustment.mapped("credit")), 0.0, places=2)
        move.action_post()
        self.assertEqual(move.state, "posted")

    def test_salary_rule_analytic_mixin_and_form_view(self):
        rule_model = self.env["hr.salary.rule"]
        self.assertIn("analytic_precision", rule_model._fields)
        self.assertIn("analytic_distribution", rule_model._fields)
        form_view = rule_model.get_view(view_type="form")
        self.assertIn("arch", form_view)
        self.assertIn("account_debit", form_view["arch"])
        self.assertIn("analytic_distribution", form_view["arch"])
