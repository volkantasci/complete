# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEsgHr(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({"name": "ESG HR Isolated Company"})
        cls.department = cls.env["hr.department"].create(
            {"name": "Sustainability", "company_id": cls.company.id}
        )
        cls.job = cls.env["hr.job"].create(
            {"name": "ESG Analyst", "company_id": cls.company.id}
        )
        cls.country = cls.env.ref("base.us")
        cls.employee_type = cls.env["hr.employee.type"].create({"name": "Permanent"})
        cls.part_time_calendar = cls.env["resource.calendar"].create(
            {
                "name": "Part Time 20h",
                "company_id": cls.company.id,
                "hours_per_week": 20.0,
                "reference_calendar_id": cls.company.resource_calendar_id.id,
            }
        )

    def _employee(self, name, **extra):
        wage = extra.pop("wage", None)
        vals = {
            "name": name,
            "company_id": self.company.id,
            "department_id": extra.pop("department_id", self.department.id),
            "job_id": extra.pop("job_id", self.job.id),
            "country_id": extra.pop("country_id", self.country.id),
            "employee_type_id": extra.pop("employee_type_id", self.employee_type.id),
        }
        vals.update(extra)
        employee = self.env["hr.employee"].with_company(self.company).create(vals)
        if wage is not None:
            employee.version_id.write({"wage": wage})
            self.env.flush_all()
        return employee

    def _make_org(self):
        ceo = self._employee("Mara Chief", sex="male", wage=6240.0)
        manager = self._employee("Elena Lead", sex="female", wage=4160.0, parent_id=ceo.id)
        worker = self._employee(
            "Nora Analyst",
            sex="female",
            wage=1040.0,
            parent_id=manager.id,
            resource_calendar_id=self.part_time_calendar.id,
        )
        unspecified = self._employee("Alex Contractor")
        return ceo, manager, worker, unspecified

    def _report_row(self, employee):
        self.env.flush_all()
        return self.env["esg.employee.report"].sudo().search([("id", "=", employee.id)])

    def test_01_sql_report_parity_leadership_and_pay_gap(self):
        ceo, manager, worker, unspecified = self._make_org()
        self.env.flush_all()
        rows = self.env["esg.employee.report"].sudo().search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(4, len(rows))

        ceo_row = self._report_row(ceo)
        manager_row = self._report_row(manager)
        worker_row = self._report_row(worker)
        unspecified_row = self._report_row(unspecified)
        self.assertTrue(ceo_row)
        self.assertFalse(unspecified_row.sex)

        self.assertEqual(worker_row.leadership_level, 0)
        self.assertEqual(manager_row.leadership_level, 1)
        self.assertEqual(ceo_row.leadership_level, 2)
        self.assertEqual(unspecified_row.leadership_level, 0)

        self.assertTrue(ceo_row.is_team_leader)
        self.assertTrue(manager_row.is_team_leader)
        self.assertFalse(worker_row.is_team_leader)
        self.assertFalse(unspecified_row.is_team_leader)

        self.assertTrue(ceo_row.is_full_time)
        self.assertTrue(manager_row.is_full_time)
        self.assertFalse(worker_row.is_full_time)

        ceo_hours = ceo.resource_calendar_id.hours_per_week
        worker_hours = worker.resource_calendar_id.hours_per_week
        self.assertAlmostEqual(ceo_row.wage, 6240.0 * 12.0 / 52.0 / ceo_hours, places=4)
        self.assertAlmostEqual(worker_row.wage, 1040.0 * 12.0 / 52.0 / worker_hours, places=4)

        self.assertAlmostEqual(
            self.env["esg.employee.report"]
            .with_context(allowed_company_ids=[self.company.id])
            .get_overall_pay_gap(),
            50.0,
            places=2,
        )
        self.assertFalse(
            self.env["esg.employee.report"]
            .with_user(self._user("esg_hr_plain", ["base.group_user"]))
            .with_context(allowed_company_ids=[self.company.id])
            .get_overall_pay_gap()
        )

    def _user(self, login, group_xmlids, company_ids=None):
        return self.env["res.users"].with_context(no_reset_password=True).create(
            {
                "name": login,
                "login": login,
                "email": f"{login}@example.com",
                "company_id": self.company.id,
                "company_ids": [Command.set(company_ids or [self.company.id])],
                "group_ids": [Command.set([self.env.ref(g).id for g in group_xmlids])],
            }
        )

    def test_02_report_tables_placeholders_and_views(self):
        self._make_org()
        report = self.env["esg.report"].create(
            {
                "title": "2026 HR Disclosure",
                "report_type": "vsme_basic",
                "company_id": self.company.id,
            }
        )
        scalar = report._get_knowledge_report_hr_data(False)
        self.assertEqual(scalar["headcount"], "4")
        self.assertEqual(scalar["workforce_total"], "4")
        self.assertEqual(scalar["pay_gap"], "50.00%")
        self.assertEqual(scalar["gender_pay_gap"], "50.00%")
        tables = report._get_knowledge_report_hr_data(True)
        for key in (
            "workforce_table",
            "pay_gap_table",
            "management_gender_table",
            "contract_type_table",
            "country_table",
            "department_table",
        ):
            self.assertIn("<table", str(tables[key]))
        self.assertIn("Permanent", str(tables["contract_type_table"]))
        self.assertIn("Sustainability", str(tables["department_table"]))
        self.assertIn("United States", str(tables["country_table"]))
        self.assertIn("Leadership Level", str(tables["management_gender_table"]))
        data = report._get_knowledge_report_data()
        self.assertEqual(data["headcount"], "4")
        self.assertIn("<table", str(data["workforce_table"]))
        rendered = report._substitute_placeholders(
            "Staff: {{ headcount }}; gap: {{ pay_gap }}; {{ workforce_table }}", data
        )
        self.assertIn("Staff: 4; gap: 50.00%", rendered)
        self.assertIn("<table", rendered)
        self.assertNotIn("{{ workforce_table }}", rendered)

        sex_action = self.env.ref("esg_hr.action_esg_employee_report_sex_parity")
        pay_action = self.env.ref("esg_hr.action_esg_employee_report_pay_gap")
        self.assertEqual(sex_action.view_mode, "graph")
        self.assertEqual(pay_action.view_mode, "pivot")
        self.assertEqual(sex_action.res_model, "esg.employee.report")
        self.assertTrue(self.env.ref("esg_hr.menu_esg_social"))
        self.assertTrue(self.env.ref("esg_hr.menu_esg_sex_parity"))
        self.assertTrue(self.env.ref("esg_hr.menu_esg_pay_gap"))

    def test_03_security_fields_and_multi_company(self):
        ceo, manager, worker, unspecified = self._make_org()
        officer = self._user(
            "esg_hr_officer",
            ["base.group_user", "hr.group_hr_user"],
        )
        rows = self.env["esg.employee.report"].with_user(officer).search([])
        self.assertEqual(4, len(rows.ids))
        with self.assertRaises(AccessError):
            rows.read(["wage"])
        manager_user = self._user(
            "esg_hr_manager",
            ["base.group_user", "hr.group_hr_manager"],
        )
        manager_rows = self.env["esg.employee.report"].with_user(manager_user).search([])
        self.assertEqual(len(manager_rows), 4)
        self.assertTrue(manager_rows[:1].wage)

        other_company = self.env["res.company"].create({"name": "Other HR Company"})
        other_employee = (
            self.env["hr.employee"]
            .with_company(other_company)
            .create({"name": "Other Employee", "company_id": other_company.id, "sex": "male"})
        )
        self.env.flush_all()
        scoped_company_ids = [self.company.id]
        company_user = self._user(
            "esg_hr_company_user",
            ["base.group_user", "hr.group_hr_user"],
            company_ids=scoped_company_ids,
        )
        scoped = self.env["esg.employee.report"].with_user(company_user).search([])
        self.assertNotIn(other_employee.id, scoped.ids)
