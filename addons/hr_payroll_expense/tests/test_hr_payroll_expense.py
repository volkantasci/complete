# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestPayrollExpense(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        account_model = (
            cls.env["account.account"].sudo().with_company(cls.company)
        )
        cls.payable_account = account_model.create(
            {
                "code": "210200",
                "name": "Test Expense Payable",
                "account_type": "liability_payable",
                "reconcile": True,
            }
        )
        cls.adjustment_account = account_model.create(
            {
                "code": "696901",
                "name": "Test Payroll Adjustment",
                "account_type": "expense",
            }
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Test Salaries Expense",
                "code": "TSLRE",
                "type": "general",
                "company_id": cls.company.id,
                "default_account_id": cls.adjustment_account.id,
            }
        )
        structure_type_model = cls.env["hr.payroll.structure.type"]
        cls.pay_structure_type = structure_type_model.create(
            {"name": "Test Expense Structure Type"}
        )
        structure_model = cls.env["hr.payroll.structure"]
        cls.pay_structure = structure_model.create(
            {
                "name": "Test Expense Structure",
                'type_id': cls.pay_structure_type.id,
                "journal_id": cls.journal.id,
            }
        )
        cls.pay_structure_type.write({"default_struct_id": cls.pay_structure.id})
        cls.rule = cls.env["hr.salary.rule"].create(
            {
                "name": "Test Expense Reimbursement",
                "code": "TEST_EXP_REIMB",
                "struct_ids": [Command.set([cls.pay_structure.id])],
                "sequence": 10,
                "condition_select": "property_input",
                "amount_select": "property_input",
                "input_usage_payslip": True,
                "account_debit": cls.payable_account.id,
            }
        )
        cls.product = cls.env["product.template"].create(
            {
                "name": "Test Expense Product",
                "salary_rule_ids": [Command.set([cls.rule.id])],
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Test Expense Employee",
                "company_id": cls.company.id,
            }
        )
        version = cls.employee.version_ids[:1]
        if not version:
            version = cls.env["hr.version"].create(
                {
                    "name": "Test Expense Version",
                    'employee_id': cls.employee.id,
                    "company_id": cls.company.id,
                }
            )
        version.write(
            {
                "date_version": date(2025, 1, 1),
                "wage": 1000.0,
                'structure_type_id': cls.pay_structure_type.id,
            }
        )

    def _make_expense(self, amount=345.0):
        return self.env["hr.expense"].create(
            {
                "name": "Test Mileage",
                'employee_id': self.employee.id,
                "product_id": self.product.id,
                "price_unit": amount,
                'total_amount_currency': amount,
                "quantity": 1.0,
                "payment_mode": "payslip_account",
                "company_id": self.company.id,
                "date": date(2025, 1, 10),
            }
        )

    def _create_payslip(self):
        slip = self.env["hr.payslip"].create(
            {
                'employee_id': self.employee.id,
                'date_from': date(2025, 1, 1),
                "date_to": date(2025, 1, 31),
                "company_id": self.company.id,
            }
        )
        slip.compute_sheet()
        return slip

    def _approve_expense(self, expense):
        expense.write({"state": "approved", "refund_in_payslip": True})
        return expense

    def test_expense_links_to_payslip_inputs(self):
        expense = self._approve_expense(self._make_expense())
        slip = self._create_payslip()
        self.assertEqual(expense.payslip_id, slip)
        linked_line = slip.input_line_ids.filtered(
            lambda line: line.expense_id.id == expense.id
        )
        self.assertTrue(linked_line)
        self.assertEqual(linked_line.salary_rule_id, self.rule)
        self.assertAlmostEqual(linked_line.amount, 345.0, places=2)
        self.assertFalse(expense.is_editable)

    def test_remove_from_payslip_detaches(self):
        expense = self._approve_expense(self._make_expense())
        slip = self._create_payslip()
        expense.action_remove_from_payslip()
        self.assertFalse(expense.payslip_id)
        remaining = slip.input_line_ids.filtered(
            lambda line: line.expense_id.id == expense.id
        )
        self.assertFalse(remaining)

    def test_cancel_payslip_detaches_expenses(self):
        expense = self._approve_expense(self._make_expense())
        slip = self._create_payslip()
        slip.action_payslip_cancel()
        self.assertFalse(expense.payslip_id)

    def test_product_salary_rule_constraint(self):
        rule_not_input = self.env["hr.salary.rule"].create(
            {
                "name": "Not An Input Rule",
                "code": "TEST_NOT_INPUT",
                "struct_ids": [Command.set([self.pay_structure.id])],
                "sequence": 50,
                "amount_select": "fix",
                "amount_fix": 10.0,
            }
        )
        with self.assertRaises(ValidationError):
            self.product.salary_rule_ids = [
                Command.set([rule_not_input.id])
            ]

    def _draft_payslip(self, date_from=date(2025, 1, 1), date_to=date(2025, 1, 31), employee=None):
        return self.env["hr.payslip"].create(
            {
                "employee_id": (employee or self.employee).id,
                "date_from": date_from,
                "date_to": date_to,
                "company_id": self.company.id,
            }
        )

    def _expense_input(self, slip, expense):
        return slip.input_line_ids.filtered(
            lambda line, expense_id=expense.id: line.expense_id.id == expense_id
        )

    def test_a44_reporting_links_existing_draft_or_stays_pending(self):
        expense = self._approve_expense(self._make_expense(345.0))
        self.assertFalse(expense.payslip_id)
        slip = self._draft_payslip()
        self.assertEqual(expense.payslip_id, slip)
        line = self._expense_input(slip, expense)
        self.assertTrue(line)
        self.assertAlmostEqual(line.amount, 345.0, places=2)

    def test_a45_earliest_matching_draft_gets_expense(self):
        later = self._draft_payslip(date(2025, 2, 1), date(2025, 2, 28))
        earlier = self._draft_payslip(date(2025, 1, 1), date(2025, 1, 31))
        expense = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(expense.state, "approved")
        self.assertTrue(expense.refund_in_payslip)
        self.assertEqual(expense.payment_mode, "payslip_account")
        self.assertTrue(earlier.struct_id)
        self.assertTrue(
            expense._get_correct_salary_rule_per_expense(earlier.struct_id)
        )
        self.assertEqual(expense._get_matching_draft_payslip(), earlier)
        self.assertEqual(expense.payslip_id, earlier)
        self.assertFalse(self._expense_input(later, expense))
        # refreshing the already linked draft updates its input amount
        expense.write({"total_amount_currency": 400.0, "total_amount": 400.0})
        self.assertEqual(expense.payslip_id, earlier)
        self.assertAlmostEqual(
            self._expense_input(earlier, expense).amount, 400.0, places=2
        )

    def test_a46_write_resyncs_draft_payslips_only(self):
        first_slip = self._draft_payslip()
        expense = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(expense.payslip_id, first_slip)
        expense.write({"total_amount_currency": 500.0, "total_amount": 500.0})
        self.assertAlmostEqual(
            self._expense_input(first_slip, expense).amount, 500.0, places=2
        )
        other_employee = self.env["hr.employee"].create(
            {"name": "Other Expense Employee", "company_id": self.company.id}
        )
        other_slip = self._draft_payslip(employee=other_employee)
        expense.write({"employee_id": other_employee.id})
        self.assertFalse(self._expense_input(first_slip, expense))
        self.assertEqual(expense.payslip_id, other_slip)
        self.assertTrue(self._expense_input(other_slip, expense))
        expense.write({"refund_in_payslip": False})
        self.assertFalse(expense.payslip_id)
        self.assertFalse(self._expense_input(other_slip, expense))
        # writing the state back to a non-payable state releases the draft
        expense.write({"refund_in_payslip": True})
        self.assertEqual(expense.payslip_id, other_slip)
        expense.write({"state": "draft"})
        self.assertFalse(expense.payslip_id)
        self.assertFalse(self._expense_input(other_slip, expense))
        expense.write({"state": "approved"})
        self.assertEqual(expense.payslip_id, other_slip)
        self.assertTrue(self._expense_input(other_slip, expense))
        # a validated payslip keeps its expense through later writes
        first_slip.action_payslip_done()
        other_slip.action_payslip_done()
        validated_slip = self._draft_payslip()
        validated_expense = self._approve_expense(self._make_expense(200.0))
        self.assertEqual(validated_expense.payslip_id, validated_slip)
        validated_slip.action_payslip_done()
        validated_expense.write({"total_amount_currency": 250.0, "total_amount": 250.0})
        self.assertEqual(validated_expense.payslip_id, validated_slip)
        self.assertTrue(self._expense_input(validated_slip, validated_expense))

    def test_a47_compute_links_pending_expenses_before_computing(self):
        slip = self._draft_payslip()
        expense = self._approve_expense(self._make_expense(345.0))
        expense.with_context(skip_expense_payslip_sync=True).write(
            {"payslip_id": False}
        )
        slip._update_expense_input_line_ids()
        self.assertFalse(self._expense_input(slip, expense))
        slip.compute_sheet()
        self.assertEqual(expense.payslip_id, slip)
        self.assertTrue(self._expense_input(slip, expense))
        self.assertTrue(
            slip.line_ids.filtered(lambda line: line.salary_rule_id == self.rule)
        )

    def test_a48_remove_clears_link_and_refund_flag(self):
        slip = self._draft_payslip()
        expense = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(expense.payslip_id, slip)
        expense.action_remove_from_payslip()
        self.assertFalse(expense.payslip_id)
        self.assertFalse(expense.refund_in_payslip)
        self.assertFalse(self._expense_input(slip, expense))
        slip.compute_sheet()
        self.assertFalse(expense.payslip_id)
        self.assertFalse(self._expense_input(slip, expense))
        expense.action_report_in_next_payslip()
        self.assertEqual(expense.payslip_id, slip)
        self.assertTrue(self._expense_input(slip, expense))

    def test_a49_refuse_releases_only_draft_payslips(self):
        validated_slip = self._draft_payslip()
        validated_expense = self._approve_expense(self._make_expense(200.0))
        self.assertEqual(validated_expense.payslip_id, validated_slip)
        validated_slip.action_payslip_done()
        draft_slip = self._draft_payslip(date(2025, 2, 1), date(2025, 2, 28))
        draft_expense = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(draft_expense.payslip_id, draft_slip)
        draft_expense._do_refuse("Draft refusal")
        validated_expense._do_refuse("Validated refusal")
        self.assertFalse(draft_expense.payslip_id)
        self.assertFalse(draft_expense.refund_in_payslip)
        self.assertFalse(self._expense_input(draft_slip, draft_expense))
        self.assertEqual(validated_expense.payslip_id, validated_slip)
        self.assertFalse(validated_expense.refund_in_payslip)
        self.assertTrue(self._expense_input(validated_slip, validated_expense))

    def test_a49_refuse_wizard_accepts_validated_link(self):
        validated_slip = self._draft_payslip()
        validated_expense = self._approve_expense(self._make_expense(200.0))
        validated_slip.action_payslip_done()
        draft_slip = self._draft_payslip(date(2025, 2, 1), date(2025, 2, 28))
        draft_expense = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(draft_expense.payslip_id, draft_slip)
        action = (draft_expense | validated_expense).action_refuse()
        self.assertEqual(action["res_model"], "hr.expense.refuse.wizard")
        wizard = self.env["hr.expense.refuse.wizard"].with_context(
            **action["context"]
        ).create({"reason": "Refused via wizard"})
        wizard.action_refuse()
        self.assertFalse(draft_expense.payslip_id)
        self.assertFalse(draft_expense.refund_in_payslip)
        self.assertFalse(self._expense_input(draft_slip, draft_expense))
        self.assertEqual(validated_expense.payslip_id, validated_slip)
        self.assertFalse(validated_expense.refund_in_payslip)
        self.assertTrue(self._expense_input(validated_slip, validated_expense))

    def test_a49_action_refuse_releases_draft_link_immediately(self):
        validated_slip = self._draft_payslip()
        validated_expense = self._approve_expense(self._make_expense(200.0))
        validated_slip.action_payslip_done()
        draft_slip = self._draft_payslip(date(2025, 2, 1), date(2025, 2, 28))
        draft_expense = self._approve_expense(self._make_expense(345.0))
        action = (draft_expense | validated_expense).action_refuse()
        self.assertEqual(
            action["res_model"], "hr.expense.refuse.wizard"
        )
        self.assertFalse(draft_expense.payslip_id)
        self.assertFalse(draft_expense.refund_in_payslip)
        self.assertFalse(self._expense_input(draft_slip, draft_expense))
        self.assertEqual(validated_expense.payslip_id, validated_slip)
        self.assertFalse(validated_expense.refund_in_payslip)
        self.assertTrue(self._expense_input(validated_slip, validated_expense))

    def test_a49_write_then_refuse_unlinks_fresh_draft(self):
        slip = self._draft_payslip()
        expense = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(expense.payslip_id, slip)
        expense.write({"total_amount_currency": 360.0, "total_amount": 360.0})
        self.assertEqual(expense.payslip_id, slip)
        expense._do_refuse("Refused after write")
        self.assertFalse(expense.payslip_id)
        self.assertFalse(expense.refund_in_payslip)
        self.assertFalse(self._expense_input(slip, expense))

    def test_a49_pending_write_then_refuse_unlinks_fresh_draft(self):
        expense = self._approve_expense(self._make_expense(345.0))
        self.assertFalse(expense.payslip_id)
        slip = self._draft_payslip()
        expense.with_context(skip_expense_payslip_sync=True).write(
            {"payslip_id": False}
        )
        slip._update_expense_input_line_ids()
        self.assertFalse(self._expense_input(slip, expense))
        expense.write({"total_amount_currency": 370.0, "total_amount": 370.0})
        self.assertEqual(expense.payslip_id, slip)
        self.assertTrue(self._expense_input(slip, expense))
        expense._do_refuse("Refused after write")
        self.assertFalse(expense.payslip_id)
        self.assertFalse(expense.refund_in_payslip)
        self.assertFalse(self._expense_input(slip, expense))

    def test_a50_reset_to_draft_relinks_pending_expenses(self):
        slip = self._draft_payslip()
        first = self._approve_expense(self._make_expense(345.0))
        self.assertEqual(first.payslip_id, slip)
        slip.action_payslip_done()
        second = self._approve_expense(self._make_expense(100.0))
        self.assertFalse(second.payslip_id)
        slip.action_payslip_draft()
        self.assertEqual(second.payslip_id, slip)
        self.assertEqual(slip.expense_ids, first | second)
        self.assertTrue(self._expense_input(slip, first))
        self.assertAlmostEqual(
            self._expense_input(slip, second).amount, 100.0, places=2
        )

    def test_a51_split_buttons_hide_when_refunded_in_payslip(self):
        from lxml import etree

        view = self.env.ref("hr_expense.hr_expense_view_form")
        root = etree.fromstring(view.get_combined_arch())
        split_buttons = root.xpath("//button[@name='action_split_wizard']")
        self.assertEqual(len(split_buttons), 2)
        for button in split_buttons:
            self.assertIn("refund_in_payslip", button.get("invisible") or "")
