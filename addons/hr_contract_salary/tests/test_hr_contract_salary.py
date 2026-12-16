# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from markupsafe import Markup
from odoo import fields as odoo_fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class SalaryConfiguratorCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Salary Configurator Employee",
                "company_id": cls.env.company.id,
            }
        )
        cls.offer = cls.env["hr.contract.salary.offer"].create(
            {
                "employee_id": cls.employee.id,
                "company_id": cls.env.company.id,
                "job_title": "Payroll Specialist",
                "salary_amount": 5000.0,
                "contract_start_date": odoo_fields.Date.today(),
            }
        )

    def test_offer_token_and_url(self):
        self.assertTrue(self.offer.access_token)
        self.assertIn(
            "/salary_package/simulation/offer/", self.offer.url
        )
        self.assertTrue(
            self.offer._check_access_token(self.offer.access_token)
        )
        with self.assertRaises(AccessError):
            self.offer._check_access_token("invalid-token")
        old_token = self.offer.access_token
        self.offer.action_regenerate_token()
        self.assertNotEqual(self.offer.access_token, old_token)

    def test_offer_expiration_cron(self):
        offer = self.env["hr.contract.salary.offer"].create(
            {
                "employee_id": self.employee.id,
                "company_id": self.env.company.id,
                "salary_amount": 4000.0,
                "contract_start_date": odoo_fields.Date.today(),
            }
        )
        offer.write(
            {
                "offer_create_date": odoo_fields.Datetime.now()
                - timedelta(days=60),
                "validity_days_count": 30,
            }
        )
        self.env[
            "hr.contract.salary.offer"
        ]._cron_update_offer_state()
        offer.invalidate_recordset()
        self.assertEqual(offer.state, "expired")

    def test_offer_refusal_wizard(self):
        reason = self.env.ref(
            "hr_contract_salary.offer_refusal_reason_salary"
        )
        wizard = self.env["refuse.offer.wizard"].create(
            {
                "offer_id": self.offer.id,
                "refusal_reason_id": reason.id,
            }
        )
        wizard.action_refuse()
        self.offer.invalidate_recordset()
        self.assertEqual(self.offer.state, "refused")
        self.assertEqual(self.offer.refusal_reason, reason)
        self.assertTrue(self.offer.refusal_date)

    def test_salary_package_payload_and_metrics(self):
        payload = self.offer._get_salary_package_payload()
        self.assertEqual(payload["offer_id"], self.offer.id)
        self.assertIn("benefits", payload)
        self.assertIn("personal_infos", payload)
        self.assertIn("resume_categories", payload)
        metrics = self.offer._get_simulated_metrics({})
        self.assertIn("gross", metrics)
        self.assertIn("net", metrics)
        self.assertIn("employer_cost", metrics)
        self.assertGreaterEqual(metrics["gross"], 0.0)

    def test_required_personal_info_validation(self):
        info = self.env["hr.contract.salary.personal.info"].create(
            {
                "name": "National Identification Number",
                "display_type": "text",
                "applies_on": "employee",
                "is_required": True,
            }
        )
        with self.assertRaises(ValidationError):
            self.offer._submit_salary_package({"personal_infos": {}})
        info.unlink()

    def test_submit_salary_package_creates_version(self):
        result = self.offer._submit_salary_package(
            {"personal_infos": {}}
        )
        self.assertTrue(result["success"])
        self.assertTrue(result["version_id"])
        self.offer.invalidate_recordset()
        self.assertTrue(self.offer.employee_version_id)
        self.assertEqual(self.offer.employee_version_id.wage, 5000.0)

    def test_offer_analysis_report(self):
        report = self.env["hr.contract.recruitment.report"].search(
            [("offer_id", "=", self.offer.id)]
        )
        self.assertTrue(report)
        self.assertEqual(report.offer_state, "open")
        self.assertEqual(report.in_progress, 1)
        self.assertEqual(report.fully_signed, 0)

    def test_salary_calculator_data_and_simulation(self):
        data = self.env[
            "hr.contract.salary.offer"
        ].get_salary_calculator_data(
            employee_id=self.employee.id, salary=6000.0
        )
        self.assertIn("employees", data)
        self.assertIn("metrics", data)
        metrics = self.env[
            "hr.contract.salary.offer"
        ].simulate_salary_calculator(
            employee_id=self.employee.id, salary=6000.0
        )
        self.assertIn("gross", metrics)
        self.assertIn("net", metrics)
        self.assertIn("employer_cost", metrics)
        self.assertEqual(metrics["gross"], 6000.0)
        yearly_metrics = self.env[
            "hr.contract.salary.offer"
        ].simulate_salary_calculator(
            employee_id=self.employee.id,
            salary=98400.0,
            budget_type="yearly_employer",
        )
        self.assertAlmostEqual(yearly_metrics["gross"], 8200.0)
        self.assertAlmostEqual(
            yearly_metrics["yearly_employer_cost"], 98400.0
        )

    def test_public_offer_employee_public_counts_are_safe(self):
        public = self.env["hr.employee.public"].search(
            [("employee_id", "=", self.employee.id)], limit=1
        )
        self.assertTrue(public)
        self.assertGreaterEqual(public.salary_offers_count, 1)
        self.assertGreaterEqual(public.contract_reviews_count, 0)

    def test_benefit_description_renders_sanitized_markup(self):
        benefit_type = self.env[
            "hr.contract.salary.benefit.type"
        ].create(
            {
                "name": "Markup Monthly Cash",
                "periodicity": "monthly",
            }
        )
        structure_type = self.env.ref(
            "hr_payroll.structure_type_monthly"
        )
        benefit = self.env["hr.contract.salary.benefit"].create(
            {
                "name": "Markup Commuter Benefit",
                "description": (
                    "<p>Allocate a recurring monthly commuter allowance.</p>"
                    "<script>window.alert('xss')</script>"
                ),
                "display_type": "slider",
                "is_configurable_benefit": True,
                "structure_type_id": structure_type.id,
                "benefit_type_id": benefit_type.id,
            }
        )
        payload = self.offer._get_salary_package_payload()
        serialized = next(
            item
            for item in payload["benefits"]
            if item["id"] == benefit.id
        )
        description = serialized["description"]
        self.assertIsInstance(description, Markup)
        self.assertIn("<p>", description)
        self.assertNotIn("<script", description.lower())

    def test_radio_personal_info_options_come_from_model_selection(
        self,
    ):
        gender_field = self.env["ir.model.fields"]._get(
            "hr.employee", "sex"
        ) or self.env["ir.model.fields"]._get("hr.employee", "gender")
        self.assertTrue(gender_field)
        sex_info = self.env[
            "hr.contract.salary.personal.info"
        ].create(
            {
                "name": "Sex",
                "display_type": "radio",
                "applies_on": "employee",
                "is_required": True,
                "res_field_id": gender_field.id,
            }
        )
        payload = self.offer._get_salary_package_payload()
        serialized = next(
            item
            for item in payload["personal_infos"]
            if item["id"] == sex_info.id
        )
        option_names = {
            option["name"] for option in serialized["options"]
        }
        self.assertTrue(serialized["options"])
        self.assertTrue(
            {"Male", "Female"}.issubset(option_names)
        )
        self.assertTrue(
            all(option["value"] for option in serialized["options"])
        )

    def test_salary_summary_metric_rows_are_not_duplicated(self):
        payload = self.offer._get_salary_package_payload()
        metric_codes = {"gross", "net", "benefits", "employer_cost"}
        for category in payload["resume_categories"]:
            for row in category["rows"]:
                self.assertNotIn(row["code"], metric_codes)
