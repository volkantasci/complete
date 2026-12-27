# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""On-demand screenshots for the batch 044 hr_payroll UI surfaces.

Run with R1044_SCREENS=1 make test MODULES=hr_payroll TEST_TAGS=... (the class
skips unless the flag is set so the regular suite is unaffected).
"""
import base64  #
import json  #
import os  #
import pathlib  #
import unittest  #
from datetime import date  #
from unittest import mock  #

import odoo  #
from odoo import Command  #
from odoo.tests import HttpCase, tagged  #
from odoo.tests.common import ChromeBrowser  #

FLAG = "R1044_SCREENS"  #
MARK = "R1044_SHOT "  #


@tagged("-standard", "hr_payroll_screens", "post_install", "-at_install")  #
class TestHrPayrollScreens(HttpCase):  #
    browser_size = "1600x900"  #

    @classmethod
    def setUpClass(cls):  #
        if not os.environ.get(FLAG):  #
            raise unittest.SkipTest(f"set {FLAG}=1 to capture screenshots")  #
        super().setUpClass()  #
        cls.company = cls.env.company  #
        cls.admin = cls.env.ref("base.user_admin")  #
        cls.admin.write({"lang": "en_US"})  #
        cls.has_theme = "color_scheme" in cls.env["res.users.settings"]._fields  #
        cls._prepare_data()  #

    @classmethod
    def _prepare_data(cls):  #
        env = cls.env  #
        structure_type = env.ref("hr_payroll.structure_type_monthly")  #
        structure = env.ref("hr_payroll.structure_monthly_regular_pay")  #
        employee = env["hr.employee"].create({"name": "R1 Screens Employee"})  #
        version = employee.version_ids[:1]  #
        version.write({
            "name": "R1 Screens Contract",
            "date_version": date(2026, 1, 1),
            "contract_date_start": date(2026, 1, 1),
            "wage": 3200.0,
            "structure_type_id": structure_type.id,
            "resource_calendar_id": cls.company.resource_calendar_id.id,
        })  #
        # rule with user instructions for the picker + modified flag for the banner
        rule = env.ref("hr_payroll.default_attachment_of_salary_rule")  #
        rule.write({
            "user_instructions": (
                "<p>Regular salary deduction recovered over several pay periods.</p>"
            ),
            "modified_by_user": True,
        })  #
        rule2 = env.ref("hr_payroll.default_assignment_of_salary_rule")  #
        rule2.write({
            "user_instructions": "<p>Assigns part of the salary to a third party or benefit.</p>",
        })  #
        slip = env["hr.payslip"].create({
            "employee_id": employee.id,
            "version_id": version.id,
            "struct_id": structure.id,
            "date_from": date(2026, 1, 1),
            "date_to": date(2026, 1, 31),
            "company_id": cls.company.id,
        })  #
        slip.compute_sheet()  #
        cls.slip = slip  #
        cls.employee = employee  #
        cls.version = version  #
        cls.structure = structure  #
        cls.rule = rule  #
        cls.attachment = env["hr.salary.attachment"].create({
            "employee_id": employee.id,
            "salary_rule_id": rule.id,
            "amount": 250.0,
            "date_start": date(2026, 1, 1),
            "description": "R1 Screens Adjustment",
        })  #
        cls.payrun = env["hr.payslip.run"].create({
            "structure_id": structure.id,
            "company_id": cls.company.id,
            "date_start": date(2026, 1, 1),
            "date_end": date(2026, 1, 31),
            "slip_ids": [Command.link(slip.id)],
        })  #
        env.flush_all()  #

    def _shoot(self, filename, url, ready_js, scheme="light", viewport="desktop", after_js=""):  #
        folder = pathlib.Path(odoo.tools.config["screenshots"])  #
        folder.mkdir(parents=True, exist_ok=True)  #
        settings = self.env["res.users.settings"]._find_or_create_for_user(self.admin)  #
        settings.color_scheme = scheme  #
        old_size = self.browser_size  #
        self.browser_size = "390x844" if viewport == "mobile" else "1600x900"  #
        original = ChromeBrowser._handle_console  #

        def handle(browser, type=None, args=None, **kw):  # noqa: A002
            text = str(browser._from_remoteobject(args[0])) if args else ""  #
            if text.startswith(MARK):  #
                target = folder / text[len(MARK):].strip()  #
                future = browser._websocket_send("Page.captureScreenshot", with_future=True)  #

                def save(done, target=target):  #
                    target.write_bytes(base64.b64decode(done.result(timeout=0)["data"]))  #

                future.add_done_callback(save)  #
            return original(browser, type=type, args=args, **kw)  #

        template = """
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (pred, what) => {
    for (let i = 0; i < 300; i++) {
      try { if (pred()) { return; } } catch (e) {}
      await sleep(100);
    }
    throw new Error('timeout waiting for ' + what);
  };
  __READY__
  await sleep(1200);
  __AFTER__
  await sleep(1200);
  console.log(__MARK__);
  await sleep(1500);
  console.log('test successful');
})().catch((e) => { console.error(e); throw e; });
"""  #
        code = (
            template.replace("__READY__", ready_js)
            .replace("__AFTER__", after_js)
            .replace("__MARK__", json.dumps(MARK + filename))
        )  #
        try:  #
            with mock.patch.object(ChromeBrowser, "_handle_console", handle):  #
                self.browser_js(
                    url,
                    code,
                    login="admin",
                    cookies={
                        "cids": str(self.company.id),
                        "color_scheme": scheme,
                    },
                    timeout=120,
                )  #
        finally:  #
            self.browser_size = old_size  #
        self.assertTrue((folder / filename).exists(), filename)  #

    def test_payslip_form_screens(self):  #
        url = f"/odoo/action-hr_payroll.action_hr_payslip/{self.slip.id}?cids={self.company.id}"  #
        ready = (
            "await until(() => document.querySelector('.o_hr_payroll_payslip_form'), "
            "'payslip form');"
        )  #
        self._shoot("22-payslip-form-draft.png", url, ready)  #
        self._shoot(
            "23-payslip-form-cog-menu.png",
            url,
            ready,
            after_js=(
                "await until(() => document.querySelector("
                "'.o_cp_action_menus .dropdown-toggle'), 'cog menu');"
                "document.querySelector('.o_cp_action_menus .dropdown-toggle').click();"
                "await until(() => document.querySelector("
                "'.o-dropdown--menu, .dropdown-menu.show'), 'menu');"
            ),
        )  #
        self._shoot(
            "25-payslip-form-other-info.png",
            url,
            ready,
            after_js=(
                "const tab = [...document.querySelectorAll('.o_notebook .nav-link')]"
                ".find((el) => el.textContent.includes('Other Info'));"
                "tab.click();"
                "await until(() => document.querySelector("
                "'button[data-field=\"date_from\"]'), 'other info');"
            ),
        )  #
        if self.has_theme:  #
            self._shoot(
                "35-payslip-form-validated-dark.png",
                url,
                ready,
                scheme="dark",
            )  #
        self._shoot(
            "22-payslip-form-draft.mobile.png",
            url,
            ready,
            viewport="mobile",
        )  #

    def test_payrun_workspace_rename_screens(self):  #
        url = (
            f"/odoo/action-hr_payroll.action_hr_payslip_run/{self.payrun.id}"
            f"?cids={self.company.id}"
        )  #
        ready = (
            "await until(() => document.querySelector("
            "'.o_hr_payroll_payrun_workspace'), 'payrun workspace');"
        )  #
        hover = (
            "await until(() => document.querySelector("
            "'.o_hr_payroll_payrun_rename'), 'rename pencil');"
            "document.querySelector('.o_hr_payroll_payrun_rename').focus();"
        )  #
        self._shoot("02-payrun-workspace-rename-hover.png", url, ready, after_js=hover)  #
        open_input = (
            "document.querySelector('.o_hr_payroll_payrun_rename')?.click();"
            "await until(() => document.querySelector("
            "'.o_hr_payroll_payrun_rename_input'), 'rename input');"
        )  #
        self._shoot("02b-payrun-workspace-rename-input.png", url, ready, after_js=open_input)  #

    def test_adjustment_screens(self):  #
        url = f"/odoo/action-hr_payroll.action_hr_salary_attachment?cids={self.company.id}"  #
        ready = (
            "await until(() => document.querySelector("
            "'.o_list_view .o_data_row'), 'adjustments list');"
        )  #
        self._shoot("06-payslip-adjustments-list.png", url, ready)  #
        self._shoot(
            "11-adjustments-new-wizard.png",
            url,
            ready,
            after_js=(
                "document.querySelector("
                "'.o_list_button_add, .o_control_panel .btn-primary').click();"
                "await until(() => document.querySelector("
                "'.modal .modal-title'), 'adjustment wizard');"
            ),
        )  #
        form_url = (
            f"/odoo/action-hr_payroll.action_hr_salary_attachment/{self.attachment.id}"
            f"?cids={self.company.id}"
        )  #
        form_ready = (
            "await until(() => document.querySelector('.o_form_view'), 'adjustment form');"
        )  #
        self._shoot("27-adjustment-form.png", form_url, form_ready)  #
        picker = (
            "const input = document.querySelector("
            "'.o_field_widget[name=\"salary_rule_id\"] input');"
            "input.click();"
            "await until(() => document.querySelector("
            "'.o_hr_payroll_salary_rule_option'), 'rule options');"
        )  #
        self._shoot("27b-adjustment-rule-picker.png", form_url, form_ready, after_js=picker)  #

    def test_salary_rule_reset_banner(self):  #
        url = (
            f"/odoo/action-hr_payroll.action_hr_salary_rule/{self.rule.id}"
            f"?cids={self.company.id}"
        )  #
        ready = "await until(() => document.querySelector('.o_form_view'), 'rule form');"  #
        self._shoot("09-salary-rule-reset-banner.png", url, ready)  #

    def test_payrun_and_payslip_lists(self):  #
        run_url = f"/odoo/action-hr_payroll.action_hr_payslip_run?cids={self.company.id}"  #
        run_ready = (
            "await until(() => document.querySelector("
            "'.o_hr_payroll_payrun_card'), 'payrun kanban');"
        )  #
        self._shoot("01-pay-runs-kanban.png", run_url, run_ready)  #
        if self.has_theme:  #
            self._shoot("36-pay-runs-dark.png", run_url, run_ready, scheme="dark")  #
        slip_url = f"/odoo/action-hr_payroll.action_hr_payslip?cids={self.company.id}"  #
        slip_ready = (
            "await until(() => document.querySelector("
            "'.o_list_view .o_data_row'), 'payslips list');"
        )  #
        self._shoot("04-payslips-list.png", slip_url, slip_ready)  #
        if self.has_theme:  #
            self._shoot("39-payslips-list-dark.png", slip_url, slip_ready, scheme="dark")  #
