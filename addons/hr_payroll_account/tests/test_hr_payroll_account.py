# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date

from odoo import Command, fields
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

    # ------------------------------------------------------------------ #
    # Wave R1 A1: accounting view Validate button is officer-only
    # ------------------------------------------------------------------ #
    def test_a1_validate_button_officer_group_in_accounting_view(self):
        from lxml import etree

        view = self.env.ref("hr_payroll.view_hr_payslip_form")
        root = etree.fromstring(view.get_combined_arch())
        buttons = root.xpath("//button[@name='action_payslip_done']")
        self.assertTrue(buttons)
        groups = buttons[0].get("groups") or ""
        self.assertIn("hr_payroll.group_hr_payroll_officer", groups)

    # ------------------------------------------------------------------ #
    # Wave R1 A7/A8: accounting date rule and journal grouping
    # ------------------------------------------------------------------ #
    def test_a7_accounting_date_defaults_and_user_date(self):
        slip = self._create_payslip(date(2025, 1, 1), date(2025, 1, 15))
        self.assertEqual(slip.date, date(2025, 1, 31))
        slip.write({"date": date(2025, 2, 15)})
        slip.write({"date_from": date(2025, 3, 1)})
        self.assertEqual(slip.date_to, date(2025, 3, 31))
        self.assertEqual(slip.date, date(2025, 2, 15))
        slip.write({"date": False})
        slip.write({"date_from": date(2025, 2, 1)})
        self.assertEqual(slip.date_to, date(2025, 2, 28))
        self.assertEqual(slip.date, date(2025, 2, 28))

    def test_a7_refund_and_correction_defaults(self):
        refund = self.env["hr.payslip"].create(
            {
                "employee_id": self.employee.id,
                "date_from": date(2025, 1, 1),
                "date_to": date(2025, 1, 31),
                "company_id": self.company.id,
                "is_refund_payslip": True,
            }
        )
        self.assertEqual(
            refund.date, fields.Date.to_date(refund.create_date)
        )
        correction = self.env["hr.payslip"].create(
            {
                "employee_id": self.employee.id,
                "date_from": date(2025, 1, 1),
                "date_to": date(2025, 1, 31),
                "company_id": self.company.id,
                "is_correction_payslip": True,
                "done_date": fields.Datetime.to_datetime("2025-02-03 10:00:00"),
            }
        )
        self.assertEqual(correction.date, date(2025, 2, 3))
        empty_correction = self.env["hr.payslip"].create(
            {
                "employee_id": self.employee.id,
                "date_from": date(2025, 1, 1),
                "date_to": date(2025, 1, 31),
                "company_id": self.company.id,
                "is_correction_payslip": True,
            }
        )
        self.assertFalse(empty_correction.date)
        empty_correction.write(
            {"done_date": fields.Datetime.to_datetime("2025-02-04 10:00:00")}
        )
        self.assertEqual(empty_correction.date, date(2025, 2, 4))

    def test_a8_batch_grouping_by_accounting_date(self):
        self.company.write({"batch_payroll_move_lines": True})
        self._make_version()
        run = self.env["hr.payslip.run"].create(
            {
                "name": "A8 Batch Pay Run",
                "date_start": date(2025, 2, 1),
                "date_end": date(2025, 2, 28),
                "structure_id": self.pay_structure.id,
                "company_id": self.company.id,
            }
        )
        first = self.env["hr.payslip"].create(
            {
                "employee_id": self.employee.id,
                "date_from": date(2025, 2, 1),
                "date_to": date(2025, 2, 15),
                "company_id": self.company.id,
                "payslip_run_id": run.id,
            }
        )
        second = self.env["hr.payslip"].create(
            {
                "employee_id": self.employee.id,
                "date_from": date(2025, 2, 1),
                "date_to": date(2025, 2, 28),
                "company_id": self.company.id,
                "payslip_run_id": run.id,
            }
        )
        third = self.env["hr.payslip"].create(
            {
                "employee_id": self.employee.id,
                "date_from": date(2025, 3, 1),
                "date_to": date(2025, 3, 31),
                "company_id": self.company.id,
                "payslip_run_id": run.id,
            }
        )
        (first | second | third).compute_sheet()
        run.action_validate()
        self.assertEqual(first.move_id, second.move_id)
        self.assertEqual(second.date, date(2025, 2, 28))
        self.assertEqual(third.date, date(2025, 3, 31))
        self.assertNotEqual(first.move_id, third.move_id)
        self.assertEqual(first.move_id.date, date(2025, 2, 28))
        self.assertEqual(third.move_id.date, date(2025, 3, 31))

    # ------------------------------------------------------------------ #
    # Wave R1 A10: No Journal warning uses the payslip's own company
    # ------------------------------------------------------------------ #
    def test_a10_no_journal_warning_uses_payslip_company(self):
        warning = self.env.ref(
            "hr_payroll_account.hr_payroll_warning_no_journal"
        )
        self.assertEqual(warning.warning_type, "python")
        company_b = self.env["res.company"].create(
            {"name": "Warning Session Company B"}
        )
        self.env.user.company_ids |= company_b
        slip_a = self._create_payslip(date(2025, 4, 1), date(2025, 4, 30))
        env_b = self.env(
            context={
                **self.env.context,
                "allowed_company_ids": [company_b.id, self.company.id],
            }
        )
        slip_b = env_b["hr.payslip"].browse(slip_a.id)
        self.assertFalse(warning._matches_record(slip_b))
        self.pay_structure.with_company(self.company).journal_id = False
        self.assertTrue(warning._matches_record(slip_b))

    # ------------------------------------------------------------------ #
    # Wave R1 A11: chart template sets archived structures too
    # ------------------------------------------------------------------ #
    def test_a11_chart_template_archived_payroll_structure(self):
        country = self.env.ref("base.us")
        company = self.env["res.company"].create(
            {
                "name": "Chart Payroll Company",
                "country_id": country.id,
            }
        )
        self.env.user.company_ids |= company
        self.env = self.env(context={**self.env.context, "allowed_company_ids": [company.id]})
        structure_type = self.env["hr.payroll.structure.type"].create(
            {"name": "Chart Payroll Type"}
        )
        net_category = self.env.ref("hr_payroll.NET", raise_if_not_found=False)
        if not net_category:
            net_category = self.env["hr.salary.rule.category"].create(
                {"name": "Net", "code": "NET"}
            )
        active_structure = self.env["hr.payroll.structure"].create(
            {
                "name": "Chart Active Structure",
                "type_id": structure_type.id,
                "country_id": country.id,
            }
        )
        archived_structure = self.env["hr.payroll.structure"].create(
            {
                "name": "Chart Archived Structure",
                "type_id": structure_type.id,
                "country_id": country.id,
            }
        )
        active_rule = self.env["hr.salary.rule"].create(
            {
                "name": "Chart Active Net",
                "code": "CHART_ACTIVE_NET",
                "struct_ids": [Command.set([active_structure.id])],
                "category_ids": [Command.set([net_category.id])],
                "amount_select": "fix",
                "amount_fix": 1000.0,
            }
        )
        archived_rule = self.env["hr.salary.rule"].create(
            {
                "name": "Chart Archived Net",
                "code": "CHART_ARCHIVED_NET",
                "struct_ids": [Command.set([archived_structure.id])],
                "category_ids": [Command.set([net_category.id])],
                "amount_select": "fix",
                "amount_fix": 1000.0,
            }
        )
        archived_structure.active = False
        self.env["account.chart.template"].try_loading(
            "generic_coa", company=company, install_demo=False
        )
        self.assertTrue(active_structure.journal_id)
        self.assertTrue(archived_structure.with_company(company).journal_id)
        self.assertEqual(
            active_structure.journal_id.code,
            archived_structure.with_company(company).journal_id.code,
        )
        for rule in (active_rule, archived_rule):
            self.assertTrue(rule.with_company(company).account_credit)
        self.assertEqual(
            active_rule.with_company(company).account_credit,
            archived_rule.with_company(company).account_credit,
        )
