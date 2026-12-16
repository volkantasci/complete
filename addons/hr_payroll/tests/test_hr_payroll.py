# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta  #

from odoo import Command, fields  #
from odoo.exceptions import AccessError, UserError, ValidationError  #
from odoo.tests import tagged
from odoo.tests.common import TransactionCase  #
from psycopg2 import IntegrityError  #


@tagged("post_install", "-at_install")  #
class TestHrPayroll(TransactionCase):  #
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.structure = cls.env.ref("hr_payroll.structure_monthly_regular_pay")  #
        cls.structure_type = cls.env.ref("hr_payroll.structure_type_monthly")  #
        if "journal_id" in cls.structure._fields and not cls.structure.journal_id:  #
            journal = cls.env["account.journal"].search(  #
                [("company_id", "=", cls.company.id), ("type", "=", "general")],  #
                limit=1,
            )
            if journal:
                cls.structure.journal_id = journal  #
        cls.employee = cls._make_employee("Payroll Core Employee", 3000.0)  #
        cls.version = cls.employee.version_ids[:1]  #

    @classmethod
    def _make_employee(cls, name, wage):  #
        employee = cls.env["hr.employee"].create({  #
            "name": name,
            "company_id": cls.company.id,
        })
        version = employee.version_ids[:1]  #
        if not version:
            version = cls.env["hr.version"].create({  #
                "name": f"{name} Contract",
                "employee_id": employee.id,
                "company_id": cls.company.id,
            })
        version.write({
            "name": f"{name} Contract",
            "date_version": date(2026, 1, 1),  #
            "contract_date_start": date(2026, 1, 1),  #
            "wage": wage,
            "structure_type_id": cls.structure_type.id,  #
            "resource_calendar_id": cls.company.resource_calendar_id.id,  #
        })
        return employee

    def _create_payslip(self, employee=None, version=None, month=1):  #
        employee = employee or self.employee  #
        version = version or employee.version_ids[:1]  #
        date_from = date(2026, month, 1)  #
        next_m = date(2027, 1, 1) if month == 12 else date(2026, month + 1, 1)
        date_to = next_m - timedelta(days=1)  #
        return self.env["hr.payslip"].create({  #
            "employee_id": employee.id,
            "version_id": version.id,
            "struct_id": self.structure.id,  #
            "date_from": date_from,
            "date_to": date_to,
            "company_id": employee.company_id.id or self.company.id,  #
        })

    def test_a2_structure_rules_parameters_and_computation(self):  #
        parameter = self.env["hr.rule.parameter"].create({  #
            "name": "A2 Test Parameter",
            "code": "A2_TEST_PARAM",
        })
        self.env["hr.rule.parameter.value"].create([  #
            {
                "rule_parameter_id": parameter.id,  #
                "date_from": date(2025, 1, 1),  #
                "parameter_value": "0.10",
            },
            {
                "rule_parameter_id": parameter.id,  #
                "date_from": date(2026, 1, 1),  #
                "parameter_value": "0.20",
            },
        ])
        old_value = parameter._get_parameter_from_code(  #
            "A2_TEST_PARAM", date=date(2025, 6, 1)  #
        )
        new_value = parameter._get_parameter_from_code(  #
            "A2_TEST_PARAM", date=date(2026, 2, 1)  #
        )
        self.assertAlmostEqual(old_value, 0.10)  #
        self.assertAlmostEqual(new_value, 0.20)  #

        self.env["hr.salary.rule"].create({  #
            "name": "A2 Extra Rule",
            "code": "A2_EXTRA",
            "sequence": 5,
            "round_of_computation": 1,
            "struct_ids": [Command.link(self.structure.id)],  #
            "category_ids": [Command.link(self.env.ref("hr_payroll.COMP").id)],  #
            "amount_select": "fix",
            "amount_fix": 42.0,
            "condition_select": "none",
        })
        slip = self._create_payslip()
        slip.compute_sheet()
        codes = slip.line_ids.mapped("code")  #
        for code in ("BASIC", "GROSS", "NET", "A2_EXTRA"):  #
            self.assertIn(code, codes)
        self.assertAlmostEqual(slip.basic_wage, 3000.0, places=2)  #
        self.assertAlmostEqual(slip.gross_wage, 3000.0, places=2)  #
        self.assertAlmostEqual(slip.net_wage, 3000.0, places=2)  #
        self.assertEqual(slip.error_count, 0)  #
        self.assertEqual(slip.warning_count, 0)  #

    def test_a3_worked_days_premium_categories_and_layers(self):  #
        category = self.env["hr.salary.rule.category"].create({  #
            "name": "A3 Premium Category",  #
            "code": "A3_PREMIUM",
            "is_premium_pay": True,
            "premium_amount_per_hour": 5.0,  #
        })
        work_entry_type = self.env["hr.work.entry.type"].create({  #
            "name": "A3 Work Entry Type",
            "code": "A3.WORK",
            "display_code": "A3",
            "color": 3,
            "count_as": "absence",
            "country_id": False,
            "request_unit": "day",
            "unit_of_measure": "day",
            "requires_allocation": False,
            "leave_validation_type": "hr",  #
        })
        work_entry_type.write({
            "category_ids": [Command.set([category.id])],  #
            "optional_category_ids": [Command.set([category.id])],  #
        })
        self.assertIn(category, work_entry_type.optional_category_ids)  #
        self.assertIn(category, work_entry_type.category_ids)  #

        first_slip = self._create_payslip(month=1)  #
        second_slip = self._create_payslip(month=2)  #
        (first_slip | second_slip).compute_sheet()  #
        self.assertTrue(first_slip.line_ids)  #
        self.assertTrue(second_slip.line_ids)  #
        self.assertGreaterEqual(first_slip.sum_worked_days, 0.0)  #

    def test_a4_payrun_lifecycle_correction_and_salary_increase(self):  #
        slip = self._create_payslip()
        slip.compute_sheet()
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id,  #
            "company_id": self.company.id,  #
            "date_start": date(2026, 1, 1),  #
            "date_end": date(2026, 1, 31),  #
            "slip_ids": [Command.link(slip.id)],  #
        })
        run.action_confirm()
        admin = self.env.ref("base.user_admin")  #
        self.env["hr.payslip.run"].with_user(admin).browse(run.id).action_validate()  #
        self.assertEqual(slip.state, "validated")  #
        run.action_paid()
        self.assertEqual(slip.state, "paid")  #

        wizard = self.env["hr.payslip.correction.wizard"].create({  #
            "payslip_ids": [Command.set([slip.id])],  #
        })
        wizard.action_revert_payslips()  #
        refund = self.env["hr.payslip"].search([  #
            ("origin_payslip_id", "=", slip.id),  #
            ("is_refund_payslip", "=", True),  #
        ])
        self.assertTrue(refund)
        self.assertTrue(any(line.amount < 0 for line in refund.line_ids))  #

        blocking_warning = self.env["hr.payroll.warning"].create({  #
            "name": "A4 Blocking Warning",  #
            "warning_type": "domain",
        "model_id": self.env.ref("hr_payroll.model_hr_payslip").id,  #
            "warning_domain": f"[('employee_id', '=', {self.employee.id})]",  #
            "block_payslips": True,
            "visible_to": "officer",
        })
        blocked_slip = self._create_payslip(month=3)  #
        blocked_slip.compute_sheet()
        with self.assertRaises(UserError):  #
            blocked_slip.with_user(admin).action_payslip_done()  #
        blocking_warning.unlink()

        increase_employee = self._make_employee("A4 Increase Employee", 2000.0)  #
        increase = self.env["hr.payroll.salary.increase"].create({  #
            "employee_ids": [Command.set([increase_employee.id])],  #
            "increase_date": date(2026, 6, 1),  #
            "increase_rate": 10.0,
            "extra_amount": 100.0,
            "applied_on": "full",
        })
        increase.action_confirm()
        wages = increase_employee.version_ids.mapped("wage")  #
        self.assertTrue(any(abs(wage - 2300.0) < 0.01 for wage in wages))  #

    def test_a5_salary_adjustments_recurring_fixed_and_bulk(self):  #
        rule = self.env.ref("hr_payroll.default_attachment_of_salary_rule")  #
        adjustment = self.env["hr.salary.attachment"].create({  #
            "employee_id": self.employee.id,  #
            "company_id": self.company.id,  #
            "salary_rule_id": rule.id,
            "description": "A5 Fixed Adjustment",  #
            "amount": 100.0,
            "is_recurring": False,
            "date_start": date(2026, 1, 1),  #
            "date_end": date(2026, 12, 31),  #
        })
        self.assertAlmostEqual(adjustment.remaining_amount, 100.0)  #
        self.assertAlmostEqual(adjustment._get_payment_amount(40.0), 40.0)  #
        slip = self._create_payslip()
        adjustment.record_payment(slip, 100.0)  #
        self.assertEqual(adjustment.state, "2_close")  #
        self.assertAlmostEqual(adjustment.paid_amount, 100.0)  #
        self.assertIn(slip, adjustment.payslip_ids)  #

        with self.assertRaises((IntegrityError, ValidationError)):  #
            self.env["hr.salary.attachment"].create({  #
                "employee_id": self.employee.id,  #
                "company_id": self.company.id,  #
                "salary_rule_id": rule.id,
                "description": "A5 Invalid",
                "amount": -10.0,
                "date_start": date(2026, 1, 1),  #
            })
            self.env.flush_all()

        other = self._make_employee("A5 Other Employee", 2500.0)  #
        wizard = self.env["hr.salary.attachment.generate.multi.wizard"].create({  #
            "employee_ids": [Command.set([self.employee.id, other.id])],  #
            "salary_rule_id": rule.id,
            "description": "A5 Bulk Adjustment",  #
            "amount": 50.0,
            "is_recurring": True,
            "date_start": date(2026, 2, 1),  #
            "date_end": date(2026, 12, 31),  #
            "date_estimated_end": date(2026, 12, 31),  #
        })
        wizard.action_generate_salary_adjustments()  #
        self.assertEqual(
            self.env["hr.salary.attachment"].search_count([  #
                ("description", "=", "A5 Bulk Adjustment"),  #
            ]),
            2,
        )

    def _make_leave_work_entry_type(self):  #
        return self.env["hr.work.entry.type"].create({  #
            "name": "C2 Paid Leave",
            "code": "C2.LEAVE",
            "display_code": "C2L",
            "color": 5,
            "count_as": "absence",
            "country_id": False,
            "request_unit": "day",
            "unit_of_measure": "day",
            "requires_allocation": False,
            "leave_validation_type": "hr",  #
            "time_off_selectable": True,
        })

    def test_a2_percentage_rule_referencing_basic(self):  #
        rule = self.env["hr.salary.rule"].create({  #
            "name": "C1 Employer Contribution",  #
            "code": "C1_EMPLOYER",
            "sequence": 210,
            "round_of_computation": 2,
            "struct_ids": [Command.link(self.structure.id)],  #
            "category_ids": [Command.link(self.env.ref("hr_payroll.COMP").id)],  #
            "condition_select": "none",
            "amount_select": "percentage",  #
            "amount_percentage": 12.0,
            "amount_percentage_base": "BASIC",  #
        })
        slip = self._create_payslip(month=5)  #
        slip.compute_sheet()
        line = slip.line_ids.filtered(lambda item: item.salary_rule_id == rule)  #
        self.assertTrue(line)
        self.assertAlmostEqual(line.amount, 3000.0, places=2)  #
        self.assertAlmostEqual(line.rate, 12.0, places=2)  #
        self.assertAlmostEqual(line.total, 360.0, places=2)  #

    def test_a3_worked_days_keep_regular_and_leave_lines(self):  #
        leave_type = self._make_leave_work_entry_type()  #
        leave = self.env["hr.leave"].create({  #
            "employee_id": self.employee.id,  #
            "work_entry_type_id": leave_type.id,  #
            "request_date_from": date(2026, 12, 7),  #
            "request_date_to": date(2026, 12, 9),  #
        })
        leave.action_approve(check_state=False)  #
        self.assertEqual(leave.state, "validate")  #
        slip = self._create_payslip(month=12)  #
        slip.compute_sheet()
        work_type = self.structure.type_id.default_work_entry_type_id  #
        work_lines = slip.worked_days_line_ids.filtered(  #
            lambda line: line.work_entry_type_id == work_type  #
        )
        leave_lines = slip.worked_days_line_ids.filtered(  #
            lambda line: line.work_entry_type_id == leave_type  #
        )
        self.assertAlmostEqual(sum(work_lines.mapped("number_of_days")), 20.0, places=2)  #
        self.assertAlmostEqual(sum(leave_lines.mapped("number_of_days")), 3.0, places=2)  #
        self.assertAlmostEqual(sum(work_lines.mapped("number_of_hours")), 160.0, places=2)  #
        self.assertAlmostEqual(sum(leave_lines.mapped("number_of_hours")), 24.0, places=2)  #
        self.assertAlmostEqual(slip.sum_worked_days, 23.0, places=2)  #

    def test_a5_salary_attachment_autopopulates_payrun_draft(self):  #
        rule = self.env.ref("hr_payroll.default_attachment_of_salary_rule")  #
        adjustment = self.env["hr.salary.attachment"].create({  #
            "employee_id": self.employee.id,  #
            "company_id": self.company.id,  #
            "salary_rule_id": rule.id,
            "description": "C2 Recurring Adjustment",  #
            "amount": 125.0,
            "is_recurring": True,
            "date_start": date(2026, 1, 1),  #
            "date_end": date(2026, 12, 31),  #
        })
        slip = self._create_payslip(month=6)  #
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id,  #
            "company_id": self.company.id,  #
            "date_start": date(2026, 6, 1),  #
            "date_end": date(2026, 6, 30),  #
            "slip_ids": [Command.link(slip.id)],  #
        })
        run.action_confirm()
        self.assertIn(adjustment, slip.salary_attachment_ids)  #
        input_line = slip.input_line_ids.filtered(  #
            lambda line: line.salary_rule_id == rule  #
        )
        self.assertTrue(input_line)
        self.assertAlmostEqual(sum(input_line.mapped("amount")), 125.0, places=2)  #
        self.assertAlmostEqual(slip.net_wage, 2875.0, places=2)  #

    def test_a6_dashboard_warnings_snooze_and_headcount(self):  #
        assistant_group = self.env.ref("hr_payroll.group_hr_payroll_user")  #
        officer_group = self.env.ref("hr_payroll.group_hr_payroll_officer")  #
        base_user_group = self.env.ref("base.group_user")  #
        assistant = self.env["res.users"].with_context(no_reset_password=True).create({  #
            "name": "A6 Assistant",
            "login": "a6_payroll_assistant",  #
            "company_id": self.company.id,  #
            "company_ids": [Command.set([self.company.id])],  #
            "group_ids": [Command.set([base_user_group.id, assistant_group.id])],  #
        })
        officer = self.env["res.users"].with_context(no_reset_password=True).create({  #
            "name": "A6 Officer",
            "login": "a6_payroll_officer",  #
            "company_id": self.company.id,  #
            "company_ids": [Command.set([self.company.id])],  #
            "group_ids": [Command.set([base_user_group.id, officer_group.id])],  #
        })
        version_model = self.env.ref("hr.model_hr_version")  #
        assistant_warning = self.env["hr.payroll.warning"].create({  #
            "name": "A6 Assistant Warning",  #
            "warning_type": "domain",
            "model_id": version_model.id,
            "warning_domain": f"[('id', '=', {self.version.id})]",  #
            "visible_to": "assistant",
        })
        officer_warning = self.env["hr.payroll.warning"].create({  #
            "name": "A6 Officer Warning",
            "warning_type": "domain",
            "model_id": version_model.id,
            "warning_domain": f"[('id', '=', {self.version.id})]",  #
            "visible_to": "officer",
        })
        warning_ids = [assistant_warning.id, officer_warning.id]  #
        assistant_cards = self.env["hr.payroll.warning"].with_user(  #
            assistant
        ).get_payroll_dashboard_warning_cards(warning_ids=warning_ids)  #
        self.assertEqual(
            [card["id"] for card in assistant_cards], [assistant_warning.id]  #
        )
        officer_cards = self.env["hr.payroll.warning"].with_user(  #
            officer
        ).get_payroll_dashboard_warning_cards(warning_ids=warning_ids)  #
        self.assertEqual(
            {card["id"] for card in officer_cards},  #
            {assistant_warning.id, officer_warning.id},  #
        )

        future = fields.Date.context_today(self.env.user) + timedelta(days=7)  #
        officer_warning.action_snooze(snooze_date=future)  #
        officer_cards = self.env["hr.payroll.warning"].with_user(  #
            officer
        ).get_payroll_dashboard_warning_cards(warning_ids=warning_ids)  #
        self.assertEqual(
            [card["id"] for card in officer_cards], [assistant_warning.id]  #
        )

        headcount = self.env["hr.payroll.headcount"].create({  #
            "company_id": self.company.id,  #
            "date_from": date(2026, 1, 1),  #
            "date_to": date(2026, 12, 31),  #
        })
        headcount.action_populate()
        self.assertGreaterEqual(headcount.employee_count, 1)  #
        self.assertTrue(headcount.line_ids)  #

    def test_a13_rbac_public_profile_and_company_isolation(self):  #
        assistant_group = self.env.ref("hr_payroll.group_hr_payroll_user")  #
        base_user_group = self.env.ref("base.group_user")  #
        assistant = self.env["res.users"].with_context(no_reset_password=True).create({  #
            "name": "A13 Assistant",
            "login": "a13_payroll_assistant",  #
            "company_id": self.company.id,  #
            "company_ids": [Command.set([self.company.id])],  #
            "group_ids": [Command.set([base_user_group.id, assistant_group.id])],  #
        })
        draft_slip = self._create_payslip(month=4)  #
        draft_slip.compute_sheet()
        with self.assertRaises(UserError):  #
            draft_slip.with_user(assistant).action_payslip_done()  #

        rule = self.env.ref("hr_payroll.default_basic_salary_rule")  #
        with self.assertRaises(AccessError):  #
            rule.with_user(assistant).write({"name": "A13 Forbidden"})  #

        plain_user = self.env["res.users"].with_context(no_reset_password=True).create({  #
            "name": "A13 Plain User",
            "login": "a13_plain_user",
            "company_id": self.company.id,  #
            "company_ids": [Command.set([self.company.id])],  #
            "group_ids": [Command.set([base_user_group.id])],  #
        })
        public_employees = self.env["hr.employee.public"].with_user(  #
            plain_user
        ).search([], limit=5)
        public_employees.read(["name"])  #

        company_b = self.env["res.company"].create({"name": "A13 Company B"})  #
        employee_b = self.env["hr.employee"].create({  #
            "name": "A13 Company B Employee",  #
            "company_id": company_b.id,
        })
        version_b = employee_b.version_ids[:1]  #
        if not version_b:
            version_b = self.env["hr.version"].create({  #
                "name": "A13 B Contract",
                "employee_id": employee_b.id,
                "company_id": company_b.id,
            })
        version_b.write({
            "date_version": date(2026, 1, 1),  #
            "contract_date_start": date(2026, 1, 1),  #
            "wage": 1000.0,
            "structure_type_id": self.structure_type.id,  #
        })
        slip_b = self.env["hr.payslip"].create({  #
            "employee_id": employee_b.id,
            "version_id": version_b.id,
            "struct_id": self.structure.id,  #
            "date_from": date(2026, 1, 1),  #
            "date_to": date(2026, 1, 31),
            "company_id": company_b.id,
        })
        visible = self.env["hr.payslip"].with_user(assistant).search([  #
            ("id", "=", slip_b.id),
        ])
        self.assertFalse(visible)
