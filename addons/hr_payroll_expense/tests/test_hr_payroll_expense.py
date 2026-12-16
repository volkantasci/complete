# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPayrollExpense(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.payable_account = cls.env["account.account"].sudo().with_company(
            cls.company
        ).create({
            "code": "210200",
            "name": "Test Expense Payable",
            "account_type": "liability_payable",
            "reconcile": True,
        })
        cls.adjustment_account = cls.env["account.account"].sudo().with_company(
            cls.company
        ).create({
            "code": "696901",
            "name": "Test Payroll Adjustment",
            "account_type": "expense",
        })
        cls.journal = cls.env["account.journal"].create({
            "name": "Test Salaries Expense",
            "code": "TSLRE",
            "type": "general",
            "company_id": cls.company.id,
            "default_account_id": cls.adjustment_account.id,
        })
        cls.structure_type = cls.env["hr.payroll.structure.type"].create({
            "name": "Test Expense Structure Type",
        })
        cls.structure = cls.env["hr.payroll.structure"].create({
            "name": "Test Expense Structure",
            "type_id": cls.structure_type.id,
            "journal_id": cls.journal.id,
        })
        cls.structure_type.write({"default_struct_id": cls.structure.id})
        cls.rule = cls.env["hr.salary.rule"].create({
            "name": "Test Expense Reimbursement",
            "code": "TEST_EXP_REIMB",
            "struct_ids": [Command.set([cls.structure.id])],
            "sequence": 10,
            "condition_select": "property_input",
            "amount_select": "property_input",
            "input_usage_payslip": True,
            "account_debit": cls.payable_account.id,
        })
        cls.product = cls.env["product.template"].create({
            "name": "Test Expense Product",
            "salary_rule_ids": [Command.set([cls.rule.id])],
        })
        cls.employee = cls.env["hr.employee"].create({
            "name": "Test Expense Employee",
            "company_id": cls.company.id,
        })
        version = cls.employee.version_ids[:1]
        if not version:
            version = cls.env["hr.version"].create({
                "name": "Test Expense Version",
                "employee_id": cls.employee.id,
                "company_id": cls.company.id,
            })
        version.write({
            "date_version": date(2025, 1, 1),
            "wage": 1000.0,
            "structure_type_id": cls.structure_type.id,
        })

    def _make_expense(self, amount=345.0):
        return self.env["hr.expense"].create({
            "name": "Test Mileage",
            "employee_id": self.employee.id,
            "product_id": self.product.id,
            "price_unit": amount,
            "total_amount_currency": amount,
            "quantity": 1.0,
            "payment_mode": "payslip_account",
            "company_id": self.company.id,
            "date": date(2025, 1, 10),
        })

    def _create_payslip(self):
        slip = self.env["hr.payslip"].create({
            "employee_id": self.employee.id,
            "date_from": date(2025, 1, 1),
            "date_to": date(2025, 1, 31),
            "company_id": self.company.id,
        })
        slip.compute_sheet()
        return slip

    def _approve_expense(self, expense):
        expense.write({"state": "approved", "refund_in_payslip": True})
        return expense

    def test_expense_links_to_payslip_inputs(self):
        expense = self._approve_expense(self._make_expense())
        slip = self._create_payslip()
        self.assertEqual(expense.payslip_id, slip)
        line = slip.input_line_ids.filtered(
            lambda ln: ln.expense_id.id == expense.id
        )
        self.assertTrue(line)
        self.assertEqual(line.salary_rule_id, self.rule)
        self.assertAlmostEqual(line.amount, 345.0, places=2)
        # Editing is locked while the expense is attached to a payslip.
        self.assertFalse(expense.is_editable)

    def test_remove_from_payslip_detaches(self):
        expense = self._approve_expense(self._make_expense())
        slip = self._create_payslip()
        expense.action_remove_from_payslip()
        self.assertFalse(expense.payslip_id)
        self.assertFalse(
            slip.input_line_ids.filtered(
                lambda ln: ln.expense_id.id == expense.id
            )
        )

    def test_cancel_payslip_detaches_expenses(self):
        expense = self._approve_expense(self._make_expense())
        slip = self._create_payslip()
        slip.action_payslip_cancel()
        self.assertFalse(expense.payslip_id)

    def test_product_salary_rule_constraint(self):
        from odoo.exceptions import ValidationError

        rule_not_input = self.env["hr.salary.rule"].create({
            "name": "Not An Input Rule",
            "code": "TEST_NOT_INPUT",
            "struct_ids": [Command.set([self.structure.id])],
            "sequence": 50,
            "amount_select": "fix",
            "amount_fix": 10.0,
        })
        with self.assertRaises(ValidationError):
            self.product.salary_rule_ids = [Command.set([rule_not_input.id])]

