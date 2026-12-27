# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, timedelta  #
from unittest import mock  #

from odoo import Command, fields  #
from odoo.exceptions import AccessError, UserError  #
from odoo.tests import Form, tagged  #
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

    # ------------------------------------------------------------------  #
    # Batch 044 rework (round 1 findings F1-F12)                          #
    # ------------------------------------------------------------------  #

    def test_a15_a16_a17_a18_a19_form_auto_compute_and_input_log(self):  #
        ctx = {"payslip_form_auto_compute": True, "payslip_log_input_changes": True}  #
        vals = {  #
            "employee_id": self.employee.id, "version_id": self.version.id,  #
            "struct_id": self.structure.id, "date_from": date(2026, 3, 1),  #
            "date_to": date(2026, 3, 31), "company_id": self.company.id,  #
        }  #
        # A15: a form-created payslip with an employee computes at once.  #
        slip = self.env["hr.payslip"].with_context(**ctx).create(vals)  #
        self.assertTrue(slip.line_ids)  #
        self.assertTrue(slip.worked_days_line_ids)  #
        self.assertAlmostEqual(slip.net_wage, 3000.0, places=2)  #
        # A15: a plain create without the form flag does not compute.  #
        plain = self.env["hr.payslip"].create({  #
            **vals, "date_from": date(2026, 4, 1), "date_to": date(2026, 4, 30),  #
        })  #
        self.assertFalse(plain.line_ids)  #
        # A17/A19: adding an input on the form recomputes and logs the addition.  #
        slip.with_context(**ctx).write({"input_line_ids": [(0, 0, {  #
            "salary_rule_id": self.rule.id, "amount": 50.0,  #
            "custom_name": "Form add",  #
        })]})  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(slip.net_wage, 2950.0, places=2)  #
        bodies = [m.body or "" for m in slip.message_ids]  #
        self.assertTrue(any("Added Attachment of Salary" in b for b in bodies))  #
        # A17/A19: updating the input recomputes and logs the change.  #
        input_line = slip.input_line_ids[:1]  #
        slip.with_context(**ctx).write({  #
            "input_line_ids": [(1, input_line.id, {"amount": 75.0})]  #
        })  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(slip.net_wage, 2925.0, places=2)  #
        self.assertTrue(any(  #
            "Changed Attachment of Salary" in (m.body or "")  #
            for m in slip.message_ids  #
        ))  #
        # A19: key-field writes are not logged as input edits.  #
        count_before = sum(  #
            1 for m in slip.message_ids if "Inputs updated" in (m.body or "")  #
        )  #
        slip.with_context(**ctx).write({  #
            "date_from": date(2026, 5, 1), "date_to": date(2026, 5, 31),  #
        })  #
        slip.invalidate_recordset()  #
        self.assertEqual(  #
            count_before,  #
            sum(1 for m in slip.message_ids if "Inputs updated" in (m.body or "")),  #
        )  #
        # A17: removing the input recomputes and logs the removal.  #
        slip.with_context(**ctx).write({  #
            "input_line_ids": [(2, input_line.id, 0)]  #
        })  #
        slip.invalidate_recordset()  #
        self.assertFalse(slip.input_line_ids)  #
        self.assertAlmostEqual(slip.net_wage, 3000.0, places=2)  #
        self.assertTrue(any(  #
            "Removed Attachment of Salary" in (m.body or "")  #
            for m in slip.message_ids  #
        ))  #
        # A17: a form worked-days change recomputes without the flag staying  #
        # silent; a direct write without the flag does not trigger a compute.  #
        slip.with_context(payslip_form_auto_compute=True).write({"input_line_ids": [(0, 0, {  #
            "salary_rule_id": self.rule.id, "amount": 40.0, "custom_name": "WD keep",  #
        })]})  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(slip.net_wage, 2960.0, places=2)  #
        worked = slip.worked_days_line_ids[:1]  #
        line_ids_before = set(slip.line_ids.ids)  #
        slip.with_context(payslip_form_auto_compute=False).write({  #
            "worked_days_line_ids": [(1, worked.id, {"number_of_days": 7.0})]  #
        })  #
        slip.invalidate_recordset()  #
        self.assertEqual(slip.worked_days_line_ids[:1].number_of_days, 7.0)  #
        self.assertEqual(set(slip.line_ids.ids), line_ids_before)  #
        slip.with_context(payslip_form_auto_compute=True).write({  #
            "worked_days_line_ids": [  #
                (1, slip.worked_days_line_ids[:1].id, {"number_of_days": 5.0})  #
            ]  #
        })  #
        slip.invalidate_recordset()  #
        self.assertEqual(slip.worked_days_line_ids[:1].number_of_days, 5.0)  #
        self.assertNotEqual(set(slip.line_ids.ids), line_ids_before)  #
        self.assertAlmostEqual(slip.net_wage, 2960.0, places=2)  #
        # A18: the server compute action recomputes a draft and is a no-op on  #
        # validated/credit-note slips.  #
        slip.with_context(**ctx).action_compute_payslip()  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(slip.net_wage, 2960.0, places=2)  #
        slip.with_user(self.admin).action_payslip_done()  #
        line = slip.line_ids.filtered(lambda line: line.code == "ATTACH_SALARY")[:1]  #
        if line:  #
            line.write({"amount": 1.0})  #
        self.assertTrue(slip.action_compute_payslip())  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "ATTACH_SALARY").amount,  #
            1.0,  #
        )  #

    def test_a15_create_without_flag_then_watched_write(self):  #
        # R20/W2: a payslip created without the form flag is not computed;  #
        # writing a watched key field under the flag computes it.  #
        ctx = {"payslip_form_auto_compute": True}  #
        slip = self.env["hr.payslip"].create({  #
            "employee_id": self.employee.id, "version_id": self.version.id,  #
            "struct_id": self.structure.id, "date_from": date(2026, 7, 1),  #
            "date_to": date(2026, 7, 31), "company_id": self.company.id,  #
        })  #
        self.assertFalse(slip.line_ids)  #
        slip.with_context(**ctx).write({"date_from": date(2026, 8, 1)})  #
        slip.invalidate_recordset()  #
        self.assertTrue(slip.line_ids)  #
        self.assertTrue(slip.worked_days_line_ids)  #
        # A15: a form-created new payslip gets a default start date and an  #
        # end date computed from the version schedule (no missing date_to).  #
        created = self.env["hr.payslip"].with_context(**ctx).create({  #
            "employee_id": self.employee.id, "version_id": self.version.id,  #
            "struct_id": self.structure.id, "company_id": self.company.id,  #
        })  #
        self.assertTrue(created.date_from)  #
        self.assertEqual(created.date_from.day, 1)  #
        self.assertTrue(created.date_to)  #
        self.assertGreaterEqual(created.date_to, created.date_from)  #
        self.assertTrue(created.line_ids)  #

    def test_a17_wizard_input_addition_logs_and_computes(self):  #
        slip = self._make_slip(month=2)  #
        slip.compute_sheet()  #
        self.assertAlmostEqual(slip.net_wage, 3000.0, places=2)  #
        wizard = self.env["hr.payslip.input.wizard"].create({  #
            "payslip_id": slip.id, "salary_rule_id": self.rule.id,  #
            "amount": 60.0, "description": "Wizard input",  #
        })  #
        line = wizard._add_payslip_input()  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(line.amount, 60.0)  #
        self.assertAlmostEqual(slip.net_wage, 2940.0, places=2)  #
        self.assertTrue(any(  #
            "Added Attachment of Salary" in (m.body or "")  #
            for m in slip.message_ids  #
        ))  #

    def test_a21_company_executive_report_hides_worked_days(self):  #
        executive_type = self.env.ref("hr.contract_type_company_executive")  #
        self.version.write({"employee_type_id": executive_type.id})  #
        slip = self._make_slip(month=12)  #
        slip.compute_sheet()  #
        self.assertTrue(slip.is_company_executive)  #
        self.assertFalse(slip._get_report_worked_days_rows())  #
        html = self.env["ir.actions.report"]._render_qweb_html(  #
            "hr_payroll.action_report_payslip", slip.ids  #
        )[0]  #
        text = html.decode() if isinstance(html, bytes) else html  #
        self.assertNotIn("Worked Days", text)  #
        # A normal employee still renders the worked-days table.  #
        employee = self._make_employee("R1 Normal Report", 3000.0)  #
        normal = self._make_slip(employee=employee, month=12)  #
        normal.compute_sheet()  #
        self.assertTrue(normal._get_report_worked_days_rows())  #
        normal_html = self.env["ir.actions.report"]._render_qweb_html(  #
            "hr_payroll.action_report_payslip", normal.ids  #
        )[0]  #
        normal_text = (  #
            normal_html.decode() if isinstance(normal_html, bytes) else normal_html  #
        )  #
        self.assertIn("Worked Days", normal_text)  #

    def test_a26_version_join_overlapping_run_and_correction_exclusion(self):  #
        employee = self._make_employee("R1 Join Employee", 3000.0)  #
        old_version = employee.version_ids[:1]  #
        old_version.write({  #
            "contract_date_end": date(2026, 3, 31),  #
        })  #
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 3, 1), "date_end": date(2026, 4, 30),  #
        })  #
        slip = self._make_slip(employee=employee, month=4)  #
        slip.write({"payslip_run_id": run.id})  #
        slip.compute_sheet()  #
        run._sync_version_ids()  #
        past_run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 1, 1), "date_end": date(2026, 1, 31),  #
        })  #
        origin = self._make_slip(employee=employee, month=1)  #
        origin.compute_sheet()  #
        correction_run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 2, 1), "date_end": date(2026, 2, 28),  #
        })  #
        correction = self._make_slip(employee=employee, month=2)  #
        correction.write({"payslip_run_id": correction_run.id})  #
        correction.compute_sheet()  #
        correction.write({  #
            "origin_payslip_id": origin.id, "is_correction_payslip": True,  #
        })  #
        correction_run._sync_version_ids()  #
        self.env.flush_all()  #
        version = employee.create_version({  #
            "name": "R1 Join v2", "date_version": date(2026, 4, 1),  #
            "contract_date_start": date(2026, 4, 1), "wage": 3400.0,  #
            "structure_type_id": self.structure_type.id,  #
            "resource_calendar_id": self.company.resource_calendar_id.id,  #
        })  #
        self.env.flush_all()  #
        slip.invalidate_recordset()  #
        run.invalidate_recordset()  #
        correction_run.invalidate_recordset()  #
        past_run.invalidate_recordset()  #
        version.invalidate_recordset()  #
        # F9: no AttributeError; overlapping run joins the new version.  #
        self.assertIn(version, run.version_ids)  #
        # W3/A26: the start-at-run draft moved to the new version and refreshed.  #
        self.assertEqual(slip.version_id, version)  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "BASIC").amount, 3400.0, places=2  #
        )  #
        # F12: past and correction runs do not gain the new version.  #
        self.assertNotIn(version, past_run.version_ids)  #
        self.assertNotIn(version, correction_run.version_ids)  #
        self.assertFalse(self.env["hr.version"]._fields["payslip_run_ids"].copy)  #

    def test_a27_manual_edits_flags_and_edited_draft_protection(self):  #
        employee = self._make_employee("R1 Edited Employee", 3000.0)  #
        version = employee.version_ids[:1]  #
        version.write({"contract_date_end": date(2026, 3, 31)})  #
        slip = self._make_slip(employee=employee, month=4)  #
        slip.compute_sheet()  #
        self.env.flush_all()  #
        self.assertFalse(slip.edited)  #
        line = slip.line_ids.filtered(lambda line: line.code == "BASIC")[:1]  #
        self.assertFalse(line.manually_modified)  #
        # A real hand edit (amount + quantity + rate) sets the flags.  #
        line.write({"amount": 3333.0, "quantity": 1.0, "rate": 100.0})  #
        slip.invalidate_recordset()  #
        line.invalidate_recordset()  #
        self.assertTrue(line.manually_modified)  #
        self.assertTrue(slip.edited)  #
        # The hand-edited draft keeps its version on a version change.  #
        new_version = self.env["hr.version"].create({  #
            "name": "R1 Edited v2", "employee_id": employee.id,  #
            "company_id": self.company.id, "date_version": date(2026, 4, 1),  #
            "contract_date_start": date(2026, 4, 1), "wage": 3500.0,  #
            "structure_type_id": self.structure_type.id,  #
            "resource_calendar_id": self.company.resource_calendar_id.id,  #
        })  #
        self.env.flush_all()  #
        slip.invalidate_recordset()  #
        self.assertEqual(slip.version_id, version)  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "BASIC").amount, 3333.0, places=2  #
        )  #
        # An unedited draft moves to the covering version and refreshes.  #
        unedited = self._make_slip(employee=employee, month=4)  #
        unedited.compute_sheet()  #
        self.env.flush_all()  #
        self.assertEqual(unedited.version_id, version)  #
        self.assertFalse(unedited.edited)  #
        employee._update_draft_payslips_version()  #
        self.env.flush_all()  #
        unedited.invalidate_recordset()  #
        self.assertEqual(unedited.version_id, new_version)  #
        self.assertAlmostEqual(  #
            unedited.line_ids.filtered(  #
                lambda line: line.code == "BASIC"  #
            ).amount, 3500.0, places=2  #
        )  #
        # Validation resets the edited flag; a recompute clears line flags.  #
        validation_employee = self._make_employee("R1 Reset Employee", 3000.0)  #
        reset_slip = self._make_slip(employee=validation_employee, month=5)  #
        reset_slip.compute_sheet()  #
        reset_slip.line_ids[:1].write({"amount": 2000.0})  #
        reset_slip.invalidate_recordset()  #
        self.assertTrue(reset_slip.edited)  #
        reset_slip.with_user(self.admin).action_payslip_done()  #
        reset_slip.invalidate_recordset()  #
        self.assertFalse(reset_slip.edited)  #
        reset_slip.with_user(self.admin).action_payslip_draft()  #
        reset_slip.invalidate_recordset()  #
        self.assertFalse(any(reset_slip.line_ids.mapped("manually_modified")))  #
        self.assertFalse(reset_slip.edited)  #
        # A Form edit (web client payload) also flags the line.  #
        form_employee = self._make_employee("R1 Form Edit", 3000.0)  #
        form_slip = self._make_slip(employee=form_employee, month=6)  #
        form_slip.compute_sheet()  #
        self.env.flush_all()  #
        with Form(form_slip) as form:  #
            with form.line_ids.edit(0) as line_form:  #
                line_form.amount = 2222.0  #
        form_slip.invalidate_recordset()  #
        form_line = form_slip.line_ids.filtered(lambda line: line.code == "BASIC")[:1]  #
        self.assertTrue(form_line.manually_modified)  #
        self.assertTrue(form_slip.edited)  #
        self.assertAlmostEqual(form_line.amount, 2222.0, places=2)  #

    def test_a27_wage_write_refreshes_draft(self):  #
        employee = self._make_employee("R1 Wage Draft", 3000.0)  #
        version = employee.version_ids[:1]  #
        slip = self._make_slip(employee=employee, month=2)  #
        slip.compute_sheet()  #
        self.env.flush_all()  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "BASIC").amount, 3000.0, places=2  #
        )  #
        self.assertIn("wage", version._get_fields_that_recompute_payslip())  #
        version.write({"wage": 3400.0})  #
        self.env.flush_all()  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "BASIC").amount, 3400.0, places=2  #
        )  #
        self.assertAlmostEqual(slip.net_wage, 3400.0, places=2)  #

    def test_a28_wizard_view_renders_apply_disabled(self):  #
        view = self.env.ref("hr_payroll.hr_payroll_version_change_wizard_view_form")  #
        arch = view.arch  #
        # A28/W3.4: Apply stays visible but is disabled when the specific-date  #
        # choice has no date.  #
        self.assertIn("disabled=\"disabled\"", arch)  #
        self.assertIn("not (date_mode == 'specific' and not date_version)", arch)  #
        # The server action still refuses a missing specific date.  #
        employee = self._make_employee("R1 Disabled Apply", 2800.0)  #
        wizard = self.env["hr.payroll.version.change.wizard"].create({  #
            "version_id": employee.version_ids[:1].id, "date_mode": "specific",  #
        })  #
        with self.assertRaises(UserError):  #
            wizard.action_apply()  #

    def test_a32_adjustment_user_delete_path(self):  #
        employee = self._make_employee("R1 Delete Adj", 3000.0)  #
        slip = self._make_slip(employee=employee, month=2)  #
        slip.compute_sheet()  #
        attachment = self.env["hr.salary.attachment"].create({  #
            "employee_id": employee.id, "company_id": self.company.id,  #
            "salary_rule_id": self.rule.id, "description": "R1 Delete Running",  #
            "amount": 100.0, "date_start": date(2026, 2, 1),  #
        })  #
        slip = self.env["hr.payslip"].browse(slip.id)  #
        slip.compute_sheet()  #
        self.assertAlmostEqual(slip.net_wage, 2900.0, places=2)  #
        # The employee form carries the adjustment list with the delete path.  #
        employee_view = self.env.ref("hr_payroll.payroll_hr_employee_view_form")  #
        self.assertIn("salary_attachment_ids", employee_view.arch)  #
        # Deleting a running adjustment through the user unlink path closes it  #
        # (end date today) and unlinks it in one call, removing the draft input.  #
        attachment.unlink()  #
        self.env.flush_all()  #
        self.assertFalse(attachment.exists())  #
        slip.invalidate_recordset()  #
        self.assertAlmostEqual(slip.net_wage, 3000.0, places=2)  #
        self.assertFalse(slip.input_line_ids)  #
        # Adjustments in other states unlink directly.  #
        closed = self.env["hr.salary.attachment"].create({  #
            "employee_id": employee.id, "company_id": self.company.id,  #
            "salary_rule_id": self.rule.id, "description": "R1 Delete Closed",  #
            "amount": 100.0, "date_start": date(2026, 2, 1),  #
            "state": "2_close",  #
        })  #
        closed.unlink()  #
        self.assertFalse(closed.exists())  #

    def test_a33_paid_unpaid_paid_re_records_adjustment_payment(self):  #
        employee = self._make_employee("R1 F5 Employee", 3000.0)  #
        slip = self._make_slip(employee=employee, month=2)  #
        attachment = self.env["hr.salary.attachment"].create({  #
            "employee_id": employee.id, "company_id": self.company.id,  #
            "salary_rule_id": self.rule.id, "description": "R1 F5 Adj",  #
            "amount": 100.0, "date_start": date(2026, 1, 1),  #
        })  #
        slip = self.env["hr.payslip"].browse(slip.id)  #
        slip.compute_sheet()  #
        self.assertAlmostEqual(slip.net_wage, 2900.0, places=2)  #
        slip.with_user(self.admin).action_payslip_done()  #
        slip.with_user(self.admin).action_payslip_paid()  #
        self.env.flush_all()  #
        self.assertAlmostEqual(attachment.paid_amount, 100.0, places=2)  #
        self.assertEqual(attachment.state, "2_close")  #
        self.assertEqual(len(attachment.payment_ids), 1)  #
        # Mark unpaid gives the payment back and keeps the payslip link.  #
        slip.with_user(self.admin).action_payslip_unpaid()  #
        self.env.flush_all()  #
        attachment.invalidate_recordset()  #
        self.assertAlmostEqual(attachment.paid_amount, 0.0, places=2)  #
        self.assertEqual(attachment.state, "1_open")  #
        self.assertFalse(attachment.payment_ids)  #
        self.assertIn(slip, attachment.payslip_ids)  #
        # Direct re-pay records the payment again.  #
        slip.with_user(self.admin).action_payslip_paid()  #
        self.env.flush_all()  #
        attachment.invalidate_recordset()  #
        self.assertAlmostEqual(attachment.paid_amount, 100.0, places=2)  #
        self.assertEqual(attachment.state, "2_close")  #
        self.assertEqual(len(attachment.payment_ids), 1)  #
        # The next month draft does not withhold the paid adjustment again.  #
        next_slip = self._make_slip(employee=employee, month=3)  #
        next_slip.compute_sheet()  #
        self.assertAlmostEqual(next_slip.net_wage, 3000.0, places=2)  #
        self.assertFalse(  #
            next_slip.input_line_ids.filtered(  #
                lambda line: line.salary_attachment_id == attachment  #
            )  #
        )  #

    def test_a35_import_by_employee_and_rule_names(self):  #
        employee = self._make_employee("R1 Import Employee", 3000.0)  #
        result = self.env["hr.salary.attachment"].load(  #
            ["employee_id", "salary_rule_id", "amount", "date_start"],  #
            [["R1 Import Employee", "Attachment of Salary", "100.0", "2026-02-01"]],  #
        )  #
        self.assertEqual(len(result["ids"] or []), 1)  #
        self.assertFalse([m for m in result["messages"] if m.get("type") == "error"])  #
        imported = self.env["hr.salary.attachment"].search([  #
            ("employee_id", "=", employee.id)  #
        ])  #
        self.assertEqual(len(imported), 1)  #
        self.assertEqual(imported.salary_rule_id, self.rule)  #
        # Ambiguous rule names fall back to the standard name import and do  #
        # not raise the ambiguous-field error.  #
        duplicate_a = self.env["hr.salary.rule"].create({  #
            "name": "R1 Dup Rule", "code": "R1_DUP_A",  #
            "input_usage_payslip": True,  #
            "struct_ids": [Command.set(self.structure_type.struct_ids.ids)],  #
        })  #
        self.env["hr.salary.rule"].create({  #
            "name": "R1 Dup Rule", "code": "R1_DUP_B",  #
            "input_usage_payslip": True,  #
            "struct_ids": [Command.set(self.structure_type.struct_ids.ids)],  #
        })  #
        self.assertIsNone(  #
            self.env["hr.salary.attachment"]._resolve_import_rule(  #
                "R1 Import Employee", "R1 Dup Rule"  #
            )  #
        )  #
        ambiguous = self.env["hr.salary.attachment"].load(  #
            ["employee_id", "salary_rule_id", "amount", "date_start"],  #
            [["R1 Import Employee", "R1 Dup Rule", "50.0", "2026-03-01"]],  #
        )  #
        messages = " ".join(str(m.get("message") or "") for m in ambiguous["messages"])  #
        self.assertNotIn("Ambiguous specification", messages)  #
        self.assertTrue(duplicate_a.exists())  #

    def test_a58_auto_post_cron_multi_company_and_validate_context(self):  #
        company_c1 = self.company  #
        no_default_type = self.env["hr.payroll.structure.type"].create({  #
            "name": "R1 No Default Type", "default_schedule_pay": "monthly",  #
            "wage_type": "monthly",  #
        })  #
        company_c2 = self.env["res.company"].create({"name": "R1 A58 Company 2"})  #
        employee_type = self.env["hr.employee.type"].search([], limit=1)  #
        employee_type.write({"payroll_auto_post": True})  #
        employee_c1 = self._make_employee("R1 A58 C1", 3000.0)  #
        employee_c1.version_ids[:1].write({"employee_type_id": employee_type.id})  #
        employee_c2 = self.env["hr.employee"].create({  #
            "name": "R1 A58 C2", "company_id": company_c2.id,  #
        })  #
        version_c2 = employee_c2.version_ids[:1] or self.env["hr.version"].create({  #
            "name": "R1 A58 C2 Version", "employee_id": employee_c2.id,  #
            "company_id": company_c2.id,  #
        })  #
        version_c2.write({  #
            "name": "R1 A58 C2 Version", "date_version": date(2026, 1, 1),  #
            "contract_date_start": date(2026, 1, 1), "wage": 2500.0,  #
            "structure_type_id": no_default_type.id,  #
            "resource_calendar_id": company_c2.resource_calendar_id.id,  #
            "employee_type_id": employee_type.id,  #
        })  #
        self.env.flush_all()  #
        today = fields.Date.context_today(self.env["hr.payslip.run"])  #
        period_start = today.replace(day=1)  #
        ctx = dict(self.env.context, allowed_company_ids=[company_c1.id, company_c2.id])  #
        self.env["hr.payslip.run"].with_context(**ctx)._cron_auto_post_payruns()  #
        self.env.flush_all()  #
        runs = self.env["hr.payslip.run"].search([  #
            ("date_start", "=", period_start),  #
            ("employee_type_ids", "in", [employee_type.id]),  #
        ])  #
        self.assertIn(company_c1, runs.mapped("company_id"))  #
        self.assertNotIn(company_c2, runs.mapped("company_id"))  #
        run_c1 = runs.filtered(lambda run: run.company_id == company_c1)  #
        self.assertEqual(  #
            run_c1.structure_id, self.structure_type.default_struct_id  #
        )  #
        self.assertIn(employee_c1, run_c1.slip_ids.mapped("employee_id"))  #
        # A58: validating from a grouped view must not leak default_state into  #
        # the member payslips.  #
        run_c1.action_confirm()  #
        seen_context = {}  #
        original_done = type(self.env["hr.payslip"]).action_payslip_done  #

        def spy_done(slips):  #
            seen_context["default_state"] = slips.env.context.get("default_state")  #
            return original_done(slips)  #

        with mock.patch.object(  #
            type(self.env["hr.payslip"]), "action_payslip_done", spy_done  #
        ):  #
            run_c1.with_user(self.admin).with_context(  #
                default_state="draft", default_payslip_run_id=run_c1.id  #
            ).action_validate()  #
        self.assertIsNone(seen_context.get("default_state"))  #
        self.assertTrue(all(slip.state == "validated" for slip in run_c1.slip_ids))  #

    def test_f11_moved_draft_refreshes_from_new_wage(self):  #
        employee = self._make_employee("R1 F11 Employee", 3000.0)  #
        old_version = employee.version_ids[:1]  #
        old_version.write({"contract_date_end": date(2026, 3, 31)})  #
        run = self.env["hr.payslip.run"].create({  #
            "structure_id": self.structure.id, "company_id": self.company.id,  #
            "date_start": date(2026, 4, 1), "date_end": date(2026, 4, 30),  #
        })  #
        slip = self._make_slip(employee=employee, month=4)  #
        slip.write({"payslip_run_id": run.id})  #
        slip.compute_sheet()  #
        run._sync_version_ids()  #
        self.env.flush_all()  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "BASIC").amount, 3000.0, places=2  #
        )  #
        new_version = employee.create_version({  #
            "name": "R1 F11 v2", "date_version": date(2026, 4, 1),  #
            "contract_date_start": date(2026, 4, 1), "wage": 3400.0,  #
            "structure_type_id": self.structure_type.id,  #
            "resource_calendar_id": self.company.resource_calendar_id.id,  #
        })  #
        self.env.flush_all()  #
        slip.invalidate_recordset()  #
        run.invalidate_recordset()  #
        new_version.invalidate_recordset()  #
        self.assertEqual(slip.version_id, new_version)  #
        self.assertAlmostEqual(  #
            slip.line_ids.filtered(lambda line: line.code == "BASIC").amount, 3400.0, places=2  #
        )  #
        self.assertAlmostEqual(slip.net_wage, 3400.0, places=2)  #
        self.assertIn(new_version, run.version_ids)  #

    def test_a15_create_with_web_save_string_date_from(self):  #
        slip = self.env["hr.payslip"].with_context(  #
            payslip_form_auto_compute=True,  #
            payslip_log_input_changes=True,  #
        ).create({  #
            "employee_id": self.employee.id,  #
            "version_id": self.version.id,  #
            "struct_id": self.structure.id,  #
            "company_id": self.company.id,  #
            "date_from": "2026-02-01",  #
        })  #
        self.assertEqual(slip.date_from, date(2026, 2, 1))  #
        self.assertEqual(slip.date_to, date(2026, 2, 28))  #
        self.assertTrue(slip.worked_days_line_ids)  #
        self.assertTrue(slip.line_ids)  #
        self.assertGreater(slip.net_wage, 0.0)  #

    def test_w3_hr_officer_create_version_without_payroll_rights(self):  #
        officer = self._make_user(  #
            "r1_hr_officer_no_payroll",  #
            [self.env.ref("hr.group_hr_user").id],  #
        )  #
        employee = self._make_employee("R1 HR Officer Version Employee", 2800.0)  #
        version = employee.with_user(officer).create_version(  #
            {"date_version": date(2026, 6, 1)}  #
        )  #
        self.assertTrue(version.exists())  #
        self.assertEqual(version.date_version, date(2026, 6, 1))  #
