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
            "210100", "Test Net Salaries Payable", "liability_payable",
            reconcile=True,
        )
        cls.tax_account = cls._new_account(
            "360000", "Test Income Tax Payable", "liability_payable",
            reconcile=True,
        )
        cls.adjustment_account = cls._new_account(
            "696900", "Test Payroll Adjustment", "expense"
        )
        cls.journal = cls.env["account.journal"].create({
            "name": "Test Salaries",
            "code": "TSLR",
            "type": "general",
            "company_id": cls.company.id,
            "default_account_id": cls.adjustment_account.id,
        })
        cls.structure_type = cls.env["hr.payroll.structure.type"].create({
            "name": "Test Pay Structure Type",
        })
        cls.structure = cls.env["hr.payroll.structure"].create({
            "name": "Test Pay Structure",
            "type_id": cls.structure_type.id,
            "journal_id": cls.journal.id,
        })
        cls.structure_type.write({"default_struct_id": cls.structure.id})
        cls._create_rules()
        cls.employee = cls.env["hr.employee"].create({
            "name": "Test Payroll Employee",
            "company_id": cls.company.id,
        })

    @classmethod
    def _new_account(cls, code, name, account_type, reconcile=False):
        existing = cls.env["account.account"].sudo().with_company(cls.company).search(
            [("code", "=", code), ("company_ids", "in", cls.company.ids)], limit=1
        )
        if existing:
            return existing
        return cls.env["account.account"].sudo().with_company(cls.company).create({
            "code": code,
            "name": name,
            "account_type": account_type,
            "reconcile": reconcile,
        })

    @classmethod
    def _create_rules(cls):
        gross_category = cls.env.ref("hr_payroll.GROSS", raise_if_not_found=False)
        categories = (
            [Command.set([gross_category.id])] if gross_category else []
        )
        common = {
            "struct_ids": [Command.set([cls.structure.id])],
            "category_ids": categories,
            "amount_select": "fix",
        }
        cls.rule_gross = cls.env["hr.salary.rule"].create({
            **common,
            "name": "Test Gross",
            "code": "TEST_GROSS",
            "sequence": 10,
            "amount_fix": 1000.0,
            "account_debit": cls.expense_account.id,
        })
        cls.rule_tax = cls.env["hr.salary.rule"].create({
            **common,
            "name": "Test Withheld Tax",
            "code": "TEST_TAX",
            "sequence": 20,
            "amount_fix": -200.0,
            "account_debit": cls.tax_account.id,
        })
        cls.rule_net = cls.env["hr.salary.rule"].create({
            **common,
            "name": "Test Net Payable",
            "code": "TEST_NET",
            "sequence": 30,
            "amount_fix": 800.0,
            "account_credit": cls.payable_account.id,
        })

    def _make_version(self):
        version = self.employee.version_ids[:1]
        if not version:
            version = self.env["hr.version"].create({
                "name": "Test Version",
                "employee_id": self.employee.id,
                "company_id": self.company.id,
            })
        version.write({
            "date_version": date(2025, 1, 1),
            "wage": 1000.0,
            "structure_type_id": self.structure_type.id,
        })
        return version

    def _create_payslip(self, date_from, date_to, run=None):
        vals = {
            "employee_id": self.employee.id,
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
        return sorted(
            (line.account_id.id, round(line.debit, 2), round(line.credit, 2))
            for line in lines
        )

    def test_preview_matches_generated_entry(self):
        """The preview modal shows the exact balanced entry lines."""
        slip = self._create_payslip(date(2025, 1, 1), date(2025, 1, 31))
        action = slip.action_preview_account_move()
        context = dict(action.get("context") or {})
        wizard = (
            self.env["mock.account.move.wizard"]
            .with_context(context)
            .create({})
        )
        self.assertTrue(wizard.line_ids)
        self.assertAlmostEqual(wizard.total_debit, wizard.total_credit, places=2)
        self.assertFalse(slip.move_id)
        # Validating produces exactly the previewed lines.
        slip.action_payslip_done()
        self.assertTrue(slip.move_id)
        self.assertEqual(
            self._line_signature(wizard.line_ids),
            self._line_signature(slip.move_id.line_ids),
        )

    def test_individual_entry_on_direct_validation(self):
        self.company.batch_payroll_move_lines = False
        slip = self._create_payslip(date(2025, 1, 1), date(2025, 1, 31))
        slip.action_payslip_done()
        self.assertTrue(slip.move_id)
        self.assertEqual(slip.move_id.journal_id, self.journal)
        self.assertEqual(slip.move_state, "draft")
        # The draft move unlinks when the payslip is cancelled.
        slip.action_payslip_cancel()
        self.assertFalse(slip.move_id)

    def test_batch_run_consolidates_journal_entries(self):
        self.company.batch_payroll_move_lines = True
        run = self.env["hr.payslip.run"].create({
            "name": "Test Batch Pay Run",
            "date_start": date(2025, 2, 1),
            "date_end": date(2025, 2, 28),
            "structure_id": self.structure.id,
            "company_id": self.company.id,
        })
        slip = self._create_payslip(
            date(2025, 2, 1), date(2025, 2, 28), run=run
        )
        run.action_validate()
        self.assertTrue(run.move_id)
        self.assertEqual(slip.move_id, run.move_id)
        # Identical account buckets merge into one consolidated line.
        expense_lines = run.move_id.line_ids.filtered(
            lambda line: line.account_id == self.expense_account
        )
        self.assertEqual(len(expense_lines), 1)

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
        self.structure.journal_id = False
        slip = self._create_payslip(date(2025, 3, 1), date(2025, 3, 31))
        with self.assertRaises(UserError):
            slip._get_account_move_vals()
