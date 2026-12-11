# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

_EXPECTED_WAVE_E4 = [
    "approvals_purchase",
    "approvals_purchase_stock",
    "hr_sign",
    "hr_recruitment_sign",
    "whatsapp_sign",
    "documents_hr_sign",
    "hr_appraisal_skills",
    "hr_appraisal_survey",
    "base_automation_hr",
]
_FORBIDDEN_WAVE_E4 = [
    "spreadsheet_dashboard_hr_appraisal",
    "hr_payroll",
    "hr_payroll_account",
    "documents_hr_payroll",
    "hr_contract_salary",
    "sign_ai",
    "sign_itsme",
    "sign_emsigner",
    "documents_hr_expense",
]


@tagged("post_install", "-at_install")
class TestBaseAutomationHr(TransactionCase):
    def test_01_wave_e4_auto_install_graph_and_exclusions(self):
        mods = self.env["ir.module.module"].sudo().search([("name", "in", _EXPECTED_WAVE_E4)])
        by_name = {m.name: m for m in mods}
        for name in _EXPECTED_WAVE_E4:
            self.assertIn(name, by_name, f"Missing module {name}")
            mod = by_name[name]
            deps_ready = all(dep.depend_id.state == "installed" for dep in mod.dependencies_id)
            if deps_ready:
                self.assertEqual(mod.state, "installed", f"{name} should be auto-installed")
            self.assertFalse(mod.application, f"{name} must not be a standalone app")
        forbidden = (
            self.env["ir.module.module"]
            .sudo()
            .search([("name", "in", _FORBIDDEN_WAVE_E4), ("state", "=", "installed")])
        )
        self.assertFalse(
            forbidden, f"Forbidden/deferred modules installed: {forbidden.mapped('name')}"
        )

    def test_02_employee_contract_calendar_resolution_and_fallbacks(self):
        cal_32h = self.env["resource.calendar"].create(
            {
                "name": "32h Mon-Thu E4",
                "attendance_ids": [
                    Command.create(
                        {
                            "dayofweek": str(d),
                            "hour_from": 9.0,
                            "hour_to": 13.0,
                        }
                    )
                    for d in range(4)
                ]
                + [
                    Command.create(
                        {
                            "dayofweek": str(d),
                            "hour_from": 14.0,
                            "hour_to": 18.0,
                        }
                    )
                    for d in range(4)
                ],
            }
        )
        cal_fallback = self.env["resource.calendar"].create({"name": "Rule Fallback Calendar E4"})
        worker_user = self.env["res.users"].create(
            {
                "name": "Four Day Worker E4",
                "login": "four_day_worker_e4",
                "email": "four.day.e4@example.com",
            }
        )
        no_emp_user = self.env["res.users"].create(
            {
                "name": "No Employee User E4",
                "login": "no_emp_user_e4",
                "email": "no.emp.e4@example.com",
            }
        )
        emp = self.env["hr.employee"].create(
            {
                "name": "Four Day Worker E4",
                "user_id": worker_user.id,
                "resource_calendar_id": cal_32h.id,
            }
        )
        emp_empty_user = self.env["hr.employee"].create(
            {"name": "Unlinked Employee E4", "user_id": False}
        )
        emp_model = self.env["ir.model"]._get("hr.employee")
        date_field = self.env["ir.model.fields"]._get("hr.employee", "create_date")
        user_field = self.env["ir.model.fields"]._get("hr.employee", "user_id")

        rule = self.env["base.automation"].create(
            {
                "name": "Employee Schedule Rule E4",
                "model_id": emp_model.id,
                "trigger": "on_time",
                "trg_date_id": date_field.id,
                "trg_date_range": 2,
                "trg_date_range_type": "day",
                "trg_date_range_mode": "after",
                "trg_date_calendar_id": cal_fallback.id,
                "trg_date_resource_field_id": user_field.id,
            }
        )
        self.assertEqual(rule._get_calendar(rule, emp), cal_32h)
        self.assertEqual(rule._get_calendar(rule, emp_empty_user), cal_fallback)
        partner = self.env["res.partner"].create({"name": "Partner E4", "user_id": no_emp_user.id})
        partner_rule = self.env["base.automation"].create(
            {
                "name": "Partner Rule E4",
                "model_id": self.env["ir.model"]._get("res.partner").id,
                "trigger": "on_time",
                "trg_date_id": self.env["ir.model.fields"]._get("res.partner", "create_date").id,
                "trg_date_range": 1,
                "trg_date_range_type": "day",
                "trg_date_range_mode": "after",
                "trg_date_calendar_id": cal_fallback.id,
                "trg_date_resource_field_id": self.env["ir.model.fields"]
                ._get("res.partner", "user_id")
                .id,
            }
        )
        self.assertEqual(partner_rule._get_calendar(partner_rule, partner), cal_fallback)

        rule.write({"trg_date_range_type": "hour", "trg_date_calendar_id": False})
        self.assertFalse(rule._get_calendar(rule, emp))

    def test_03_cross_bridge_rbac_isolation(self):
        alice_u = self.env["res.users"].create(
            {
                "name": "Alice Isolation E4",
                "login": "alice_iso_e4",
                "email": "alice.iso.e4@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        bob_u = self.env["res.users"].create(
            {
                "name": "Bob Isolation E4",
                "login": "bob_iso_e4",
                "email": "bob.iso.e4@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        alice_emp = self.env["hr.employee"].create(
            {"name": "Alice Isolation E4", "user_id": alice_u.id}
        )
        bob_emp = self.env["hr.employee"].create({"name": "Bob Isolation E4", "user_id": bob_u.id})
        if "action_open_documents" in alice_emp._fields or hasattr(
            alice_emp, "action_open_documents"
        ):
            with self.assertRaises(AccessError):
                alice_emp.with_user(bob_u).action_open_documents()
        if hasattr(alice_emp, "open_employee_sign_requests"):
            with self.assertRaises(AccessError):
                alice_emp.with_user(bob_u).open_employee_sign_requests()
        if "hr.appraisal.skill" in self.env:
            st = self.env["hr.skill.type"].create({"name": "Iso Type E4"})
            lv = self.env["hr.skill.level"].create(
                {"name": "L1", "level_progress": 50, "skill_type_id": st.id}
            )
            sk = self.env["hr.skill"].create({"name": "Iso Skill", "skill_type_id": st.id})
            app = self.env["hr.appraisal"].create(
                {
                    "employee_id": alice_emp.id,
                    "manager_ids": [Command.set([bob_emp.id])],
                    "date_close": fields.Date.context_today(self) + timedelta(days=7),
                }
            )
            app.action_confirm()
            with self.assertRaises(AccessError):
                self.env["hr.appraisal.skill"].with_user(alice_u).create(
                    {
                        "appraisal_id": app.id,
                        "skill_type_id": st.id,
                        "skill_id": sk.id,
                        "skill_level_id": lv.id,
                    }
                )
