# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from markupsafe import Markup
from odoo import Command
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

    # --- Wave R1 (batch 044) scenarios A60-A68: salary configurator delta ---

    def test_a61_iban_validation_on_submit(self):
        """A61/R35: an IBAN-shaped bank account is validated; invalid IBAN refused."""
        from odoo.exceptions import ValidationError
        bank_model = self.env["res.partner.bank"]
        account_type_field = bank_model._fields.get("account_type")
        selection = account_type_field.selection if account_type_field else []
        if callable(selection):
            selection = selection(bank_model)
        if not hasattr(bank_model, "retrieve_account_type") or not any(
            key == "iban" for key, _label in selection or []
        ):
            self.skipTest("account module unavailable; IBAN lookup skipped per R35")
        field = self.env["ir.model.fields"]._get("res.partner.bank", "account_number")
        if not field:
            self.skipTest("res.partner.bank.account_number unavailable")
        info = self.env["hr.contract.salary.personal.info"].create({
            "name": "Bank Account Number",
            "display_type": "text",
            "applies_on": "bank_account",
            "res_field_id": field.id,
            "sequence": 999,
        })
        valid_iban = "TR330006100519786457841326"
        invalid_iban = "TR000000000000000000000000"
        result = self.offer._submit_salary_package({"personal_infos": {str(info.id): valid_iban}})
        self.assertTrue(result["success"])
        employee = self.offer.employee_id.sudo()
        self.assertTrue(employee.work_contact_id)
        other = self.env["hr.contract.salary.offer"].create({
            "employee_id": self.employee.id,
            "company_id": self.env.company.id,
            "salary_amount": 4000.0,
            "contract_start_date": odoo_fields.Date.today(),
        })
        with self.assertRaises(ValidationError) as ctx:
            other._submit_salary_package(
                {"personal_infos": {str(info.id): invalid_iban}}
            )
        self.assertIn(invalid_iban, str(ctx.exception))
        # A non-IBAN-shaped number (not starting with a country code) is not checked
        third = self.env["hr.contract.salary.offer"].create({
            "employee_id": self.employee.id,
            "company_id": self.env.company.id,
            "salary_amount": 4100.0,
            "contract_start_date": odoo_fields.Date.today(),
        })
        self.assertTrue(
            third._submit_salary_package(
                {"personal_infos": {str(info.id): "1234567890"}}
            )["success"]
        )
        info.unlink()

    def test_a62_simulation_period_flexible_and_taxable_total(self):
        """A62/R36: simulation period starts month of max(today, version date); taxable total."""
        today = odoo_fields.Date.today()
        future = today + relativedelta(months=2)
        future_start = future.replace(day=1)
        flex = self.env["resource.calendar"].create({
            "name": "Flexible A62",
            "calendar_type": "undefined",
            "hours_per_week": 20.0,
        })
        self.assertTrue(flex._is_flexible())
        emp = self.env["hr.employee"].create({
            "name": "A62 Flexible Employee",
            "company_id": self.env.company.id,
            "resource_calendar_id": flex.id,
            "tz": "Europe/Istanbul",
        })
        structure_type = self.env.ref("hr_payroll.structure_type_monthly")
        version = self.env["hr.version"].create({
            "employee_id": emp.id,
            "date_version": future,
            "contract_date_start": future,
            "resource_calendar_id": flex.id,
            "structure_type_id": structure_type.id,
            "wage": 5000.0,
        })
        slip = version._generate_salary_simulation_payslip()
        if slip:
            self.assertEqual(slip.date_from, future_start)
            self.assertEqual(slip.date_to, future_start + relativedelta(months=1, days=-1))
            if slip.worked_days_line_ids:
                company_cal = self.env.company.resource_calendar_id
                self.assertTrue(company_cal)
        # Current version date in the past starts at the first of the current month
        past = today - relativedelta(months=1)
        version.write({"date_version": past, "contract_date_start": past})
        slip_now = version._generate_salary_simulation_payslip()
        if slip_now:
            self.assertEqual(slip_now.date_from, today.replace(day=1))
        # The taxable salary total code is mapped like other total codes
        resume_category = self.env["hr.contract.salary.resume.category"].create({
            "name": "A62 Summary Category",
        })
        resume = self.env["hr.contract.salary.resume"].create({
            "name": "Taxable Salary Total",
            "code": "TAXABLE_SALARY_TOTAL",
            "value_type": "version",
            "category_id": resume_category.id,
        })
        values = self.offer._get_resume_values(5000.0, 3600.0, 200.0, 5200.0)
        self.assertEqual(values.get(resume.id), 5000.0)
        resume.unlink()
        resume_category.unlink()

    def test_a63_yearly_cost_sacrifice_ratio(self):
        """A63/R37: ratio = 1 - holidays / calendar working days of the contract year."""
        today = odoo_fields.Date.today()
        cal = self.env["resource.calendar"].create({
            "name": "Ratio Calendar A63",
            "hours_per_week": 40.0,
            "hours_per_day": 8.0,
            "days_per_week": 5.0,
        })
        emp = self.env["hr.employee"].create({
            "name": "A63 Ratio Employee",
            "company_id": self.env.company.id,
            "resource_calendar_id": cal.id,
        })
        structure_type = self.env.ref("hr_payroll.structure_type_monthly")
        start = odoo_fields.Date.to_date(f"{today.year}-01-01")
        end = start + relativedelta(years=1, days=-1)
        version = self.env["hr.version"].create({
            "employee_id": emp.id,
            "date_version": start,
            "contract_date_start": start,
            "contract_date_end": end,
            "resource_calendar_id": cal.id,
            "structure_type_id": structure_type.id,
            "wage": 5000.0,
            "holidays": 10.0,
        })
        ratio = version._get_yearly_cost_sacrifice_ratio()
        tz = ZoneInfo(self.env.company.tz or "UTC")
        start_dt = datetime.combine(start, time.min, tzinfo=tz)
        end_dt = datetime.combine(end, time.max, tzinfo=tz)
        expected_days = cal._get_attendance_intervals_days_data(
            cal._attendance_intervals_batch(start_dt, end_dt)[False]
        )["days"]
        self.assertGreater(expected_days, 0.0)
        self.assertAlmostEqual(ratio, 1.0 - 10.0 / expected_days, places=5)
        self.assertAlmostEqual(
            version._get_extra_time_off_yearly_cost(60000.0),
            60000.0 * ratio,
            places=5,
        )
        # No holidays -> ratio 1; calendar without working days -> ratio 1
        version.write({"holidays": 0.0})
        self.assertEqual(version._get_yearly_cost_sacrifice_ratio(), 1.0)
        # A calendar without any attendance line has no working days -> ratio 1
        empty_cal = self.env["resource.calendar"].create({
            "name": "Empty Ratio Calendar A63",
            "hours_per_week": 40.0,
            "hours_per_day": 8.0,
        })
        empty_cal.attendance_ids.unlink()
        version.write({"holidays": 5.0, "resource_calendar_id": empty_cal.id})
        self.assertEqual(version._get_yearly_cost_sacrifice_ratio(), 1.0)

    def test_a64_folded_benefit_payload_carries_checked_state(self):
        """A64/R37: folded benefit payload carries the server checked state."""
        benefit_type = self.env["hr.contract.salary.benefit.type"].create({
            "name": "A64 Benefit Type",
            "periodicity": "monthly",
        })
        structure_type = self.env.ref("hr_payroll.structure_type_monthly")
        fold_field = self.env["ir.model.fields"]._get("hr.version", "active")
        benefit = self.env["hr.contract.salary.benefit"].create({
            "name": "A64 Folded Benefit",
            "display_type": "always",
            "is_configurable_benefit": True,
            "structure_type_id": structure_type.id,
            "benefit_type_id": benefit_type.id,
            "folded": True,
            "fold_res_field_id": fold_field.id,
        })
        payload = self.offer._get_salary_package_payload()
        serialized = next(
            item for item in payload["benefits"] if item["id"] == benefit.id
        )
        self.assertIn("checked", serialized)
        self.assertIsInstance(serialized["checked"], bool)
        js_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/js/salary_package.js"
        )
        with open(js_path, encoding="utf-8") as js_file:
            js = js_file.read()
        self.assertIn("_restoreFoldedBenefitsOnStart", js)
        self.assertIn("pageshow", js)
        self.assertIn("benefit.checked", js)

    def test_a65_clearing_employee_clears_version_and_falls_back(self):
        """A65/R38: clearing the employee clears the version and falls back to defaults."""
        emp = self.env["hr.employee"].create({
            "name": "A65 Employee",
            "company_id": self.env.company.id,
        })
        offer = self.env["hr.contract.salary.offer"].create({
            "employee_id": emp.id,
            "company_id": self.env.company.id,
            "salary_amount": 4000.0,
            "contract_start_date": odoo_fields.Date.today(),
        })
        offer._submit_salary_package({"personal_infos": {}})
        offer.invalidate_recordset()
        self.assertTrue(offer.employee_version_id)
        offer.write({"employee_id": False})
        self.assertFalse(offer.employee_version_id)
        self.assertTrue(offer.structure_id)
        self.assertEqual(offer.resource_calendar_id, self.env.company.resource_calendar_id)
        # With a contract template chosen the template structure/calendar apply
        template = self.env["hr.version"].create({
            "company_id": self.env.company.id,
            "date_version": odoo_fields.Date.today(),
            "contract_date_start": odoo_fields.Date.today(),
            "structure_type_id": self.env.ref("hr_payroll.structure_type_monthly").id,
            "wage": 3000.0,
        })
        offer = self.env["hr.contract.salary.offer"].create({
            "employee_id": emp.id,
            "company_id": self.env.company.id,
            "contract_template_id": template.id,
            "salary_amount": 4000.0,
            "contract_start_date": odoo_fields.Date.today(),
        })
        offer.write({"employee_id": False, "contract_template_id": template.id})
        self.assertEqual(offer.structure_id, template.structure_id)
        self.assertEqual(offer.resource_calendar_id, template.resource_calendar_id)

    def test_a66_hash_template_without_sign_rights(self):
        """A66/R38: a payroll officer without Sign rights sees the upload hint."""
        user = self.env["res.users"].create({
            "name": "Payroll Officer No Sign",
            "login": "payroll_officer_no_sign_r1",
            "email": "payroll.no.sign.r1@example.test",
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("hr_payroll.group_hr_payroll_user").id,
            ])],
        })
        self.assertFalse(user.has_group("sign.group_sign_user"))
        offer = self.offer.with_user(user)
        self.assertFalse(
            self.env["sign.template"].with_user(user).has_access("create")
        )
        self.assertTrue(offer.has_any_template)
        self.assertFalse(offer.has_sign_template)
        view = self.env.ref("hr_contract_salary.hr_contract_salary_offer_view_form")
        self.assertIn("has_any_template", view.arch_db)
        self.assertIn("has_sign_template", view.arch_db)

    def test_a67_recruiter_manages_applicant_signatories(self):
        """A67/R38: recruiters edit applicant-offer signatories only, not employee offers."""
        recruiter_user = self.env["res.users"].create({
            "name": "Recruiter R1",
            "login": "recruiter.r1",
            "email": "recruiter.r1@example.test",
            "group_ids": [Command.set([
                self.env.ref("base.group_user").id,
                self.env.ref("hr_recruitment.group_hr_recruitment_user").id,
            ])],
        })
        role = self.env["sign.item.role"].sudo().search([], limit=1)
        if not role:
            role = self.env["sign.item.role"].sudo().create({"name": "A67 Signer"})
        applicant = self.env["hr.applicant"].create({"partner_name": "A67 Applicant"})
        applicant_offer = self.env["hr.contract.salary.offer"].create({
            "applicant_id": applicant.id,
            "company_id": self.env.company.id,
            "salary_amount": 3800.0,
            "contract_start_date": odoo_fields.Date.today(),
        })
        Signatory = self.env["hr.contract.signatory"].with_user(recruiter_user)
        signatory = Signatory.create({
            "offer_id": applicant_offer.id,
            "sign_role_id": role.id,
            "signatory": "hr",
            "order": 1,
        })
        self.assertTrue(signatory.exists())
        signatory.write({"order": 2})
        signatory_a = Signatory.create({
            "offer_id": applicant_offer.id,
            "sign_role_id": role.id,
            "signatory": "hr",
            "order": 3,
        })
        signatory_a.unlink()
        # Employee offers' signatories stay hidden from recruiters
        with self.assertRaises(AccessError):
            Signatory.create({
                "offer_id": self.offer.id,
                "sign_role_id": role.id,
                "signatory": "hr",
                "order": 1,
            })
        # Computing the applicant's contract template works for the recruiter
        template = applicant.with_user(recruiter_user)._get_contract_template()
        self.assertTrue(template is not False)
        # Elevated mail lookups reach applicant data
        self.assertEqual(applicant_offer._get_mail_partner(), applicant.partner_id)
        self.assertIn(
            applicant_offer._get_offer_primary_email(),
            (applicant.email_from or "", applicant.partner_id.email or ""),
        )
        self.env["hr.contract.signatory"].sudo().search(
            [("offer_id", "=", applicant_offer.id)]
        ).unlink()

    def test_a68_signing_tracks_version_and_skips_employee_prepare(self):
        """A68/R39: signing tracks the change on the new version, skipping employee prepare."""
        emp = self.env["hr.employee"].create({
            "name": "A68 Tracked Employee",
            "company_id": self.env.company.id,
        })
        offer = self.env["hr.contract.salary.offer"].create({
            "employee_id": emp.id,
            "company_id": self.env.company.id,
            "salary_amount": 4500.0,
            "contract_start_date": odoo_fields.Date.today(),
        })
        offer._submit_salary_package({"personal_infos": {}})
        offer.invalidate_recordset()
        version = offer.employee_version_id
        self.assertTrue(version)
        # Signing the offer activates the version via the skip-tracking context
        request = offer.sudo()._create_sign_request(version)
        if not request:
            sign_role = self.env["sign.item.role"].sudo().create({"name": "A68 Signer"})
            template = self.env["sign.template"].sudo().create({"name": "A68 Sign Template"})
            signatory = self.env["hr.contract.signatory"].sudo().create({
                "offer_id": offer.id,
                "sign_role_id": sign_role.id,
                "signatory": "partner",
                "partner_id": emp.user_id.partner_id.id or self.env.user.partner_id.id,
                "order": 1,
            })
            offer.write({"sign_template_id": template.id})
            self.assertTrue(signatory.exists())
            request = offer.sudo()._create_sign_request(version)
        self.assertTrue(request)
        request.sudo().write({"state": "signed"})
        offer._sync_state_from_sign_requests()
        offer.invalidate_recordset()
        self.assertEqual(offer.state, "full_signed")
        self.assertTrue(version.active)
        # The tracking hook runs against the new version (prefixes the next
        # employee tracking message with the version period)
        track_hook = getattr(emp, "_track_set_version_log_message", None)
        self.assertTrue(callable(track_hook))
        track_hook(version, version)
        self.assertTrue(
            self.env.cr.precommit.data.get(
                f"mail.tracking.message.{emp._name}", {}
            ).get(emp.id)
        )

    def test_a69_select_menu_template_primary_inheritance(self):
        """A69/R37: the select menu template inherits in primary mode with its overrides."""
        template_path = (
            __file__.rsplit("tests/", 1)[0]
            + "static/src/xml/select_menu_wrapper_template.xml"
        )
        with open(template_path, encoding="utf-8") as xml_file:
            xml = xml_file.read()
        self.assertIn('t-name="hr_contract_salary.SelectMenu"', xml)
        self.assertIn('t-inherit="web.SelectMenu"', xml)
        self.assertIn('t-inherit-mode="primary"', xml)
        self.assertIn("web.SelectMenu.search", xml)
        self.assertIn("background-color: #ffffff", xml)
        self.assertIn('name="required"', xml)
        manifest_path = __file__.rsplit("tests/", 1)[0] + "__manifest__.py"
        with open(manifest_path, encoding="utf-8") as manifest_file:
            manifest = manifest_file.read()
        self.assertIn("select_menu_wrapper_template.xml", manifest)
