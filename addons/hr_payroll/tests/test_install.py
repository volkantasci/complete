# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import ast
from pathlib import Path

from odoo.tests import tagged
from odoo.tests.common import TransactionCase  #


@tagged("post_install", "-at_install")  #
class TestHrPayrollInstall(TransactionCase):  #
    def test_manifest_and_assets(self):  #
        module_path = Path(__file__).resolve().parents[1]  #
        manifest = ast.literal_eval((module_path / "__manifest__.py").read_text())  #
        self.assertEqual(manifest["license"], "AGPL-3")  #
        self.assertTrue(manifest["application"])  #
        self.assertTrue(manifest["installable"])  #
        self.assertIn("hr_holidays_gantt", manifest["depends"])  #
        for relative_path in manifest["data"]:  #
            self.assertTrue(
                (module_path / relative_path).is_file(),  #
                f"Missing data file {relative_path}",  #
            )
        for bundle_entries in manifest["assets"].values():  #
            for entry in bundle_entries:
                if isinstance(entry, tuple):
                    continue
                relative = entry.removeprefix("hr_payroll/")  #
                self.assertTrue(
                    list(module_path.glob(relative)),  #
                    f"Missing asset {entry}",
                )
        dark = module_path / "static/src/scss/hr_payroll.dark.scss"  #
        self.assertIn("web.assets_web_dark", manifest["assets"])  #
        self.assertIn("web.assets_backend_lazy_dark", manifest["assets"])  #
        self.assertTrue(dark.is_file())  #

    def test_install_seed_data_and_contract_ids(self):  #
        module = self.env["ir.module.module"].search(  #
            [("name", "=", "hr_payroll")], limit=1  #
        )
        self.assertTrue(module)
        self.assertEqual(module.license, "AGPL-3")  #
        self.assertTrue(module.application)  #
        self.assertFalse(module.to_buy)  #

        xmlids = [
            "hr_payroll.view_hr_payslip_form",  #
            "hr_payroll.view_hr_payslip_tree",  #
            "hr_payroll.hr_payslip_run_form",  #
            "hr_payroll.hr_payrun_payslip_kanban_card_view",  #
            "hr_payroll.hr_salary_rule_view_form",  #
            "hr_payroll.hr_payroll_structure_view_form",  #
            "hr_payroll.res_config_settings_view_form",  #
            "hr_payroll.payroll_hr_employee_view_form",  #
            "hr_payroll.hr_contract_template_view_form",  #
            "hr_payroll.hr_payroll_payment_report_view_form",  #
            "hr_payroll.hr_payroll_employee_declaration_view_tree",  #
            "hr_payroll.menu_hr_payroll_root",  #
            "hr_payroll.menu_hr_payroll_dashboard",  #
            "hr_payroll.menu_hr_payroll_employees_root",  #
            "hr_payroll.menu_hr_payroll_payslips",  #
            "hr_payroll.menu_hr_payroll_report",  #
            "hr_payroll.menu_hr_payroll_configuration",  #
            "hr_payroll.group_hr_payroll_user",  #
            "hr_payroll.group_hr_payroll_officer",  #
            "hr_payroll.group_hr_payroll_manager",  #
            "hr_payroll.group_payslip_display",  #
            "hr_payroll.action_report_payslip",  #
            "hr_payroll.action_report_light_payslip",  #
            "hr_payroll.action_report_register",  #
        ]
        for xmlid in xmlids:
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)  #

        categories = self.env["hr.salary.rule.category"].search([])  #
        self.assertTrue(
            {"BASIC", "ALW", "GROSS", "DED", "NET", "COMP", "EXTRA_HOURS"}  #
            <= set(categories.mapped("code"))  #
        )
        self.assertTrue(
            self.env.ref("hr_payroll.default_salary_rule_section", raise_if_not_found=False)  #
        )
        self.assertEqual(
            self.env["hr.contract.salary.benefit.type"].search_count([]), 6  #
        )
        self.assertTrue(
            self.env.ref("hr_payroll.structure_monthly_regular_pay", raise_if_not_found=False)  #
        )
        for xmlid in (
            "hr_payroll.default_basic_salary_rule",  #
            "hr_payroll.default_gross_salary_rule",  #
            "hr_payroll.default_deduction_salary_rule",  #
            "hr_payroll.default_attachment_of_salary_rule",  #
            "hr_payroll.default_assignment_of_salary_rule",  #
            "hr_payroll.default_child_support",  #
            "hr_payroll.default_reimbursement_salary_rule",  #
            "hr_payroll.default_net_salary_rule",  #
        ):
            self.assertTrue(self.env.ref(xmlid, raise_if_not_found=False), xmlid)  #
        self.assertTrue(
            self.env["payroll.config.settings"].search_count([  #
                ("company_id", "=", self.env.company.id)  #
            ])
        )
        light_groups = self.env["res.groups"]._get_light_group_xmlids()  #
        self.assertIn("hr_payroll.group_payslip_display", light_groups)  #
        for cron_xmlid in (
            "hr_payroll.ir_cron_update_payroll_data",  #
            "hr_payroll.ir_cron_generate_payslip_pdfs",  #
            "hr_payroll.ir_cron_send_payroll_warning_email_alert",  #
            "hr_payroll.ir_cron_auto_post_payruns",  #
        ):
            self.assertTrue(self.env.ref(cron_xmlid, raise_if_not_found=False), cron_xmlid)  #

    def test_uninstall_hook_restores_departure_params(self):  #
        from ..hooks import _post_init_hook, uninstall_hook

        _post_init_hook(self.env)
        uninstall_hook(self.env)
        icp = self.env["ir.config_parameter"].sudo()
        self.assertFalse(icp.get_str("hr_payroll.departure_access_backup"))
        self.assertFalse(icp.get_str("hr_payroll.departure_action_groups_backup"))
