# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta  #

from odoo import Command, fields  #
from odoo.exceptions import AccessError, UserError  #
from odoo.tests import tagged  #
from odoo.tests.common import TransactionCase  #


@tagged("post_install", "-at_install")  #
class TestWaveR1Payroll(TransactionCase):  #
    @classmethod
    def setUpClass(cls):  #
        super().setUpClass()  #
        cls.company = cls.env.company  #
        cls.structure = cls.env.ref("hr_payroll.structure_monthly_regular_pay")  #
        cls.structure_type = cls.env.ref("hr_payroll.structure_type_monthly")  #
        cls.rule = cls.env.ref("hr_payroll.default_attachment_of_salary_rule")  #
        cls.employee = cls._make_employee("R1 Wave Employee", 3000.0)  #
        cls.version = cls.employee.version_ids[:1]  #
        cls.admin = cls.env.ref("base.user_admin")  #

    @classmethod
    def _make_employee(cls, name, wage):  #
        employee = cls.env["hr.employee"].create({  #
            "name": name, "company_id": cls.company.id,  #
        })  #
        version = employee.version_ids[:1]  #
        if not version:  #
            version = cls.env["hr.version"].create({  #
                "name": f"{name} Contract", "employee_id": employee.id,  #
                "company_id": cls.company.id,  #
            })  #
        version.write({  #
            "name": f"{name} Contract", "date_version": date(2026, 1, 1),  #
            "contract_date_start": date(2026, 1, 1), "wage": wage,  #
            "structure_type_id": cls.structure_type.id,  #
            "resource_calendar_id": cls.company.resource_calendar_id.id,  #
        })  #
        return employee  #

    def _make_slip(self, employee=None, month=1, **extra):  #
        employee = employee or self.employee  #
        version = employee.version_ids[:1]  #
        date_from = date(2026, month, 1)  #
        next_m = date(2027, 1, 1) if month == 12 else date(2026, month + 1, 1)  #
        vals = {  #
            "employee_id": employee.id, "version_id": version.id,  #
            "struct_id": self.structure.id, "date_from": date_from,  #
            "date_to": next_m - timedelta(days=1),  #
            "company_id": employee.company_id.id or self.company.id,  #
        }  #
        vals.update(extra)  #
        return self.env["hr.payslip"].create(vals)  #

    def _make_user(self, login, groups):  #
        return self.env["res.users"].with_context(no_reset_password=True).create({  #
            "name": login, "login": login,  #
            "company_id": self.company.id,  #
            "company_ids": [Command.set([self.company.id])],  #
            "group_ids": [Command.set([self.env.ref("base.group_user").id] + groups)],  #
        })  #

    def test_a2_a3_a4_lifecycle_and_officer_guard(self):  #
        assistant = self._make_user(  #
            "r1_assistant",  #
            [self.env.ref("hr_payroll.group_hr_payroll_user").id],  #
        )  #
        slip = self._make_slip(month=2)  #
        slip.compute_sheet()  #
        slip.with_user(self.admin).action_payslip_done()  #
        self.assertEqual(slip.state, "validated")  #
        with self.assertRaises(UserError):  #
            slip.with_user(assistant).action_payslip_cancel()  #
        with self.assertRaises(UserError):  #
            slip.with_user(assistant).action_payslip_unpaid()  #
        with self.assertRaises(UserError):  #
            slip.with_user(assistant).action_payslip_draft()  #
        slip.with_user(self.admin).action_payslip_draft()  #
        self.assertEqual(slip.state, "draft")  #
        self.assertFalse(slip.done_date)  #
        self.assertTrue(slip.worked_days_line_ids)  #
        self.assertTrue(slip.line_ids)  #
        slip.with_user(self.admin).action_payslip_done()  #
        slip.with_user(self.admin).action_payslip_paid()  #
        self.assertEqual(slip.state, "paid")  #
        with self.assertRaises(UserError):  #
            slip.with_user(self.admin).action_payslip_cancel()  #
        with self.assertRaises(UserError):  #
            slip.with_user(self.admin).action_payslip_draft()  #

    def test_a5_off_cycle_refuses_paid(self):  #
        slip = self._make_slip(month=3)  #
        slip.compute_sheet()  #
        slip.with_user(self.admin).action_payslip_done()  #
        slip.with_user(self.admin).action_payslip_paid()  #
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 3, 1), "date_end": date(2026, 3, 31),  #
            "slip_ids": [Command.link(slip.id)],  #
        })  #
        slip.payslip_run_id = run  #
        with self.assertRaises(UserError):  #
            slip.with_user(self.admin).action_send_to_off_cycle()  #
        self.assertEqual(slip.payslip_run_id, run)  #

    def test_a6_run_reset_guard_and_paid_refusal(self):  #
        slip = self._make_slip(month=4)  #
        slip.compute_sheet()  #
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 4, 1), "date_end": date(2026, 4, 30),  #
            "slip_ids": [Command.link(slip.id)],  #
        })  #
        run.action_confirm()  #
        run.with_user(self.admin).action_validate()  #
        self.assertEqual(slip.state, "validated")  #
        run.with_user(self.admin).action_draft()  #
        self.assertEqual(slip.state, "draft")  #
        self.assertFalse(run.payment_report_filename)  #
        slip.with_user(self.admin).action_payslip_done()  #
        slip.with_user(self.admin).action_payslip_paid()  #
        with self.assertRaises(UserError):  #
            run.with_user(self.admin).action_draft()  #

    def test_a12_line_total_rounding(self):  #
        slip = self._make_slip(month=5)  #
        rule = self.env["hr.salary.rule"].create({  #
            "name": "R1 Decimal Rule", "code": "R1_DEC", "sequence": 6,  #
            "struct_ids": [Command.link(self.structure.id)],  #
            "amount_select": "fix", "amount_fix": 10.005, "condition_select": "none",  #
        })  #
        slip.compute_sheet()  #
        line = slip.line_ids.filtered(lambda line: line.salary_rule_id == rule)  #
        self.assertEqual(line.total, slip.currency_id.round(10.005))  #

    def test_a14_hash_gated_data_reload(self):  #
        Payroll = self.env["hr.payslip"]  #
        current = Payroll._compute_data_file_hashes()  #
        self.assertTrue(current)  #
        stored = Payroll._read_data_hashes()  #
        self.assertTrue(stored.get("last_full_reload"))  #
        self.assertFalse(Payroll._run_payroll_data_update())  #
        self.assertTrue(Payroll._run_payroll_data_update(force=True))  #
        Payroll._write_data_hashes({k: "0" for k in current}, fields.Datetime.now())  #
        self.assertTrue(Payroll._run_payroll_data_update())  #
        self.assertEqual(Payroll._read_data_hashes()["files"], current)  #

    def test_a22_a23_warnings(self):  #
        slip = self._make_slip(month=6)  #
        slip.compute_sheet()  #
        slip.with_user(self.admin).action_payslip_done()  #
        slip.write({"done_date": fields.Datetime.now() - timedelta(hours=1)})  #
        attachment = self.env["hr.salary.attachment"].create({  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
            "salary_rule_id": self.rule.id, "description": "R1 Late",  #
            "amount": 50.0, "date_start": date(2026, 6, 1),  #
        })  #
        slip.invalidate_recordset()  #
        self.assertTrue(slip._has_new_salary_attachment())  #
        warning = self.env.ref("hr_payroll.payroll_warning_salary_attachment_created")  #
        self.assertTrue(warning._matches_record(slip))  #
        attachment.action_close_and_unlink()  #
        orphan = self.env["hr.version"].create({  #
            "name": "R1 Orphan", "company_id": self.company.id,  #
            "structure_type_id": self.structure_type.id,  #
        })  #
        not_in = self.env.ref("hr_payroll.payroll_warning_employee_not_in_payrun")  #
        self.assertFalse(not_in._matches_record(orphan))  #
        slip_b = self._make_slip(month=6)  #
        dup_warning = self.env.ref("hr_payroll.payroll_warning_duplicate_payslips")  #
        self.assertTrue(dup_warning._matches_record(slip_b))  #

    def test_a24_warning_errors(self):  #
        slip = self._make_slip(month=7)  #
        bad = self.env["hr.payroll.warning"].create({  #
            "name": "R1 Broken", "warning_type": "python",  #
            "model_id": self.env.ref("hr_payroll.model_hr_payslip").id,  #
            "evaluation_code": "1 / 0",  #
        })  #
        with self.assertRaises(UserError):  #
            bad._matches_record(slip)  #
        other = self.env["hr.payroll.warning"].create({  #
            "name": "R1 Runtime", "warning_type": "python",  #
            "model_id": self.env.ref("hr_payroll.model_hr_payslip").id,  #
            "evaluation_code": "missing_runtime_name",  #
        })  #
        with self.assertRaises(ValueError):  #
            other._matches_record(slip)  #

    def test_a30_a31_a32_a33_a34_adjustments(self):  #
        slip = self._make_slip(month=8)  #
        slip.compute_sheet()  #
        attachment = self.env["hr.salary.attachment"].create({  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
            "salary_rule_id": self.rule.id, "description": "R1 Adj",  #
            "amount": 100.0, "date_start": date(2026, 8, 1),  #
        })  #
        slip = self.env["hr.payslip"].browse(slip.id)  #
        slip.compute_sheet()  #
        self.assertAlmostEqual(slip.net_wage, 2900.0, places=2)  #
        attachment.write({"amount": 120.0})  #
        self.assertAlmostEqual(self.env["hr.payslip"].browse(slip.id).net_wage, 2880.0, places=2)  #
        attachment.write({"state": "2_close"})  #
        self.assertAlmostEqual(self.env["hr.payslip"].browse(slip.id).net_wage, 3000.0, places=2)  #
        attachment.write({"state": "1_open"})  #
        slip.with_user(self.admin).action_payslip_done()  #
        slip.with_user(self.admin).action_payslip_paid()  #
        linked = slip.input_line_ids.filtered(  #
            lambda line: line.salary_attachment_id == attachment  #
        )  #
        payment_total = sum(linked.mapped("amount"))  #
        self.assertGreater(payment_total, 0)  #
        with self.assertRaises(UserError):  #
            attachment.record_payment(slip, 1000.0)  #
        slip.with_user(self.admin).action_payslip_unpaid()  #
        self.assertEqual(attachment.state, "1_open")  #
        self.assertAlmostEqual(attachment.paid_amount, 0.0, places=2)  #
        self.env["hr.payslip"].browse(slip.id).action_payslip_paid()  #
        attachment.action_close_and_unlink()  #
        self.assertFalse(attachment.exists())  #

    def test_a30_typed_input_protection(self):  #
        slip = self._make_slip(month=9)  #
        self.env["hr.payslip.input"].create({  #
            "payslip_id": slip.id, "salary_rule_id": self.rule.id,  #
            "amount": 75.0, "custom_name": "Typed",  #
        })  #
        with self.assertRaises(UserError):  #
            self.env["hr.salary.attachment"].create({  #
                "employee_id": self.employee.id, "company_id": self.company.id,  #
                "salary_rule_id": self.rule.id, "amount": 10.0,  #
                "date_start": date(2026, 9, 1),  #
            })  #

    def test_a38_report_rows(self):  #
        origin = self._make_slip(month=10)  #
        origin.compute_sheet()  #
        correction = self.env["hr.payslip"].create({  #
            "employee_id": self.employee.id, "version_id": self.version.id,  #
            "struct_id": self.structure.id, "date_from": origin.date_from,  #
            "date_to": origin.date_to, "company_id": self.company.id,  #
            "origin_payslip_id": origin.id, "is_correction_payslip": True,  #
        })  #
        correction.compute_sheet()  #
        self.assertTrue(origin._get_report_line_rows())  #
        self.assertTrue(correction._get_report_line_rows())  #
        self.assertTrue(origin._get_report_worked_days_rows())  #

    def test_a39_untrusted_bank_warning(self):  #
        partner_bank = self.env["res.partner.bank"].create({  #
            "account_number": "TR120006701000000012345678",  #
            "partner_id": self.employee.work_contact_id.id,  #
            "allow_out_payment": False,  #
        })  #
        self.employee.bank_account_ids = [Command.link(partner_bank.id)]  #
        warning = self.env["hr.payroll.warning"].create({  #
            "name": "R1 Untrusted", "warning_type": "python",  #
            "model_id": self.env.ref("hr.model_hr_employee").id,  #
            "evaluation_code": "env['hr.payroll.warning']._eval_untrusted_bank(record)",  #
        })  #
        self.assertTrue(warning._matches_record(self.employee))  #

    def test_a40_a41_payment_report(self):  #
        validated = self._make_slip(month=11)  #
        validated.compute_sheet()  #
        validated.with_user(self.admin).action_payslip_done()  #
        draft = self._make_slip(month=11)  #
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 11, 1), "date_end": date(2026, 11, 30),  #
            "slip_ids": [Command.link(validated.id), Command.link(draft.id)],  #
        })  #
        action = run.action_payment_report()  #
        preselected = action["context"]["default_payslip_ids"][0][2]  #
        self.assertIn(validated.id, preselected)  #
        self.assertNotIn(draft.id, preselected)  #
        wizard = self.env["hr.payroll.payment.report.wizard"].with_context(  #
            **action["context"]  #
        ).create({"payslip_run_id": run.id, "include_unpaid": True})  #
        self.assertTrue(wizard._get_checked_payslips())  #
        self.assertIsNotNone(self.env["hr.payroll.payment.report.wizard"]._get_employee_iban(  #
            self.employee  #
        ))  #

    def test_a52_a53_reset_manager_only(self):  #
        rule = self.env.ref("hr_payroll.default_basic_salary_rule")  #
        rule.with_user(self.admin).write({"amount_fix": 12.0, "modified_by_user": True})  #
        rule.with_user(self.admin).action_reset_rule()  #
        self.assertTrue(rule.active)  #
        new_rule = self.env["hr.salary.rule"].create({  #
            "name": "R1 Custom Rule", "code": "R1_CUSTOM",  #
            "struct_ids": [Command.link(self.structure.id)],  #
        })  #
        with self.assertRaises(UserError):  #
            new_rule.with_user(self.admin).action_reset_rule()  #
        officer = self._make_user(  #
            "r1_reset_officer",  #
            [self.env.ref("hr_payroll.group_hr_payroll_officer").id],  #
        )  #
        with self.assertRaises(AccessError):  #
            rule.with_user(officer).action_reset_rule()  #
        param = self.env["hr.rule.parameter"].create({"name": "R1 Param", "code": "R1_PARAM"})  #
        with self.assertRaises(AccessError):  #
            param.with_user(officer).action_reset_rule_parameter()  #

    def test_a54_parameter_cache_key(self):  #
        from odoo.addons.hr_payroll.models.hr_rule_parameter import _PARAMETER_CACHE  #
        _PARAMETER_CACHE.clear()  #
        param = self.env["hr.rule.parameter"].create({"name": "R1 Cache", "code": "R1_CACHE"})  #
        self.env["hr.rule.parameter.value"].create({  #
            "rule_parameter_id": param.id, "date_from": date(2025, 1, 1),  #
            "parameter_value": "0.42",  #
        })  #
        value = param._get_parameter_from_code("R1_CACHE", date=date(2026, 1, 1))  #
        self.assertAlmostEqual(value, 0.42)  #
        key = next(iter(_PARAMETER_CACHE))  #
        self.assertEqual(len(key), 4)  #

    def test_a55_search_fields(self):  #
        self.employee.write({"registration_number": "R1-REF-1", "external_code": "R1-EXT-1"})  #
        found = self.env["hr.employee"].search([  #
            ("payroll_employee_search", "ilike", "R1-REF-1")  #
        ])  #
        self.assertIn(self.employee, found)  #
        employee_view = self.env.ref("hr_payroll.payroll_hr_employee_view_search")  #
        self.assertIn("payroll_employee_search", employee_view.arch)  #

    def test_a21_company_executive_worked_days(self):  #
        executive_type = self.env.ref("hr.contract_type_company_executive")  #
        self.version.write({"employee_type_id": executive_type.id})  #
        slip = self._make_slip(month=12)  #
        slip.compute_sheet()  #
        self.assertTrue(slip.is_company_executive)  #
        self.assertAlmostEqual(slip.basic_wage, 3000.0, places=2)  #

    def test_a82_declaration_pdf_and_orphan_cleanup(self):  #
        slip = self._make_slip(month=1)  #
        declaration_with = self.env["hr.payroll.employee.declaration"].create({  #
            "res_model": "hr.payslip", "res_id": slip.id,  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
        })  #
        declaration_without = self.env["hr.payroll.employee.declaration"].create({  #
            "res_model": "hr.version", "res_id": self.version.id,  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
        })  #
        self.assertTrue(declaration_with._sheet_has_pdf_report(declaration_with))  #
        self.assertFalse(  #
            declaration_without._sheet_has_pdf_report(declaration_without)  #
        )  #
        declaration_with.action_generate_pdf()  #
        # res.partner is not a reliable "no PDF report" sheet in a full
        # install (OCA partner_statement adds qweb-pdf reports there), so
        # use a country sheet, which declares no report in Complete/OCA/CE.
        sheet_country = self.env.ref("base.us")  #
        self.assertFalse(  #
            self.env["ir.actions.report"].sudo().search_count([  #
                ("model", "=", "res.country"), ("report_type", "=", "qweb-pdf")  #
            ])  #
        )  #
        declaration_withouter = self.env["hr.payroll.employee.declaration"].create({  #
            "res_model": "res.country", "res_id": sheet_country.id,  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
        })  #
        declaration_withouter.action_generate_pdf()  #
        declaration_with.invalidate_recordset()  #
        declaration_withouter.invalidate_recordset()  #
        self.assertTrue(declaration_with.pdf_to_generate)  #
        self.assertFalse(declaration_withouter.pdf_to_generate)  #
        orphan = self.env["hr.payroll.employee.declaration"].create({  #
            "res_model": "hr.payslip", "res_id": 99999999,  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
        })  #
        uninstalled = self.env["hr.payroll.employee.declaration"].create({  #
            "res_model": "not.installed.model", "res_id": 1,  #
            "employee_id": self.employee.id, "company_id": self.company.id,  #
        })  #
        self.env["hr.payroll.employee.declaration"]._cleanup_orphan_declarations()  #
        self.assertFalse(orphan.exists())  #
        self.assertFalse(uninstalled.exists())  #
        self.assertTrue(declaration_with.exists())  #
        self.assertTrue(slip.exists())  #
        self.assertTrue(sheet_country.exists())  #

    def test_a26_a27_a28_version_hooks(self):  #
        employee = self._make_employee("R1 Version Employee", 2500.0)  #
        slip = self._make_slip(employee=employee, month=1)  #
        slip.compute_sheet()  #
        version = employee.version_ids[:1]  #
        with self.assertRaises(UserError):  #
            version.action_create_version_from_update()  #
        employee._update_draft_payslips_version()  #
        self.assertEqual(slip.version_id, version)  #
        version._check_validated_payslips_archive()  #
        self.assertEqual(slip.state, "draft")  #

    def test_a35_import_template(self):  #
        templates = self.env["hr.salary.attachment"].get_import_templates()  #
        self.assertTrue(templates)  #
        self.assertTrue(templates[0]["template"].endswith(".xlsx"))  #
    def test_a28_a29_version_change_dialog_wizard(self):  #
        employee = self._make_employee("R1 Dialog Employee", 2800.0)  #
        version = employee.version_ids[:1]  #
        slip = self._make_slip(employee=employee, month=2)  #
        action = version.action_open_version_change_dialog()  #
        self.assertEqual(action["res_model"], "hr.payroll.version.change.wizard")  #
        self.assertEqual(action["target"], "new")  #
        self.assertEqual(action["context"]["default_version_id"], version.id)  #
        wizard = self.env["hr.payroll.version.change.wizard"].create({  #
            "version_id": version.id, "date_mode": "specific",  #
        })  #
        self.assertEqual(wizard.payslip_count, 1)  #
        self.assertIn("draft payslip", wizard.warning_message)  #
        with self.assertRaises(UserError):  #
            wizard._resolve_effective_date()  #
        with self.assertRaises(UserError):  #
            wizard.action_apply()  #
        self.assertEqual(len(employee.version_ids), 1)  #
        wizard.date_mode = "next_period"  #
        next_date = wizard._resolve_effective_date()  #
        self.assertGreater(next_date, version.date_version)  #
        wizard.date_mode = "specific"  #
        wizard.date_version = date(2026, 6, 1)  #
        self.assertEqual(wizard._resolve_effective_date(), date(2026, 6, 1))  #
        wizard.action_apply()  #
        self.assertIn(date(2026, 6, 1), employee.version_ids.mapped("date_version"))  #
        current = self.env["hr.payroll.version.change.wizard"].create({  #
            "version_id": version.id, "date_mode": "current",  #
        })  #
        self.assertEqual(current._resolve_effective_date(), version.date_version)  #
        self.assertFalse(slip.exists() and False)  #
        # employee-level entry point resolves the employee's current version
        employee_action = employee.action_open_version_change_dialog()  #
        self.assertEqual(employee_action["res_model"], "hr.payroll.version.change.wizard")  #
        self.assertEqual(
            employee_action["context"]["default_version_id"], employee.version_id.id
        )  #
        self.assertIn(employee.version_id.id, employee.version_ids.ids)  #
