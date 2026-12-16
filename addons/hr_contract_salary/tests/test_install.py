# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo.tests.common import TransactionCase


class SalaryConfiguratorInstallCase(TransactionCase):
    def test_hr_contract_salary_installs_with_payroll(self):
        module = self.env["ir.module.module"].search(
            [("name", "=", "hr_contract_salary")]
        )
        self.assertEqual(module.state, "installed")
        self.assertFalse(module.auto_install)
        self.assertFalse(module.application)
        self.assertEqual(
            set(module.dependencies_id.mapped("name")),
            {
                "hr_sign",
                "http_routing",
                "hr_recruitment",
                "sign",
                "hr_payroll",
            },
        )
        self.assertTrue(
            self.env["hr.contract.salary.offer"]._fields.get(
                "access_token"
            )
        )
        self.assertTrue(
            self.env["hr.contract.salary.benefit"]._fields.get(
                "is_configurable_benefit"
            )
        )
        self.assertTrue(
            self.env["hr.contract.salary.benefit"]._fields.get(
                "slider_max"
            )
        )
        self.assertTrue(
            self.env["hr.contract.salary.benefit.value"]._fields.get(
                "benefit_id"
            )
        )
        self.assertTrue(
            self.env["hr.contract.salary.personal.info"]._fields.get(
                "display_type"
            )
        )
        self.assertTrue(
            self.env[
                "hr.contract.salary.personal.info.type"
            ]._fields.get("name")
        )
        self.assertTrue(
            self.env["hr.contract.salary.resume"]._fields.get(
                "value_type"
            )
        )
        self.assertTrue(
            self.env[
                "hr.contract.salary.resume.category"
            ]._fields.get("name")
        )
        self.assertTrue(
            self.env["hr.contract.signatory"]._fields.get(
                "sign_role_id"
            )
        )
        self.assertTrue(
            self.env[
                "hr.contract.salary.offer.refusal.reason"
            ]._fields.get("name")
        )
        self.assertTrue(
            self.env["refuse.offer.wizard"]._fields.get("offer_id")
        )
        self.assertTrue(
            self.env["hr.contract.recruitment.report"]._fields.get(
                "offer_id"
            )
        )
        self.assertTrue(
            self.env["hr.employee"]._fields.get("salary_offers_count")
        )
        self.assertTrue(
            self.env["hr.employee.public"]._fields.get(
                "salary_offers_count"
            )
        )
        self.assertTrue(
            self.env["hr.version"]._fields.get("origin_version_id")
        )
        self.assertTrue(
            self.env["hr.applicant"]._fields.get("salary_offer_ids")
        )
        self.assertTrue(
            self.env["hr.job"]._fields.get("contract_template_id")
        )
        self.assertTrue(
            self.env["sign.request"]._fields.get("salary_offer_id")
        )
        self.assertTrue(
            self.env["res.config.settings"]._fields.get(
                "access_token_validity"
            )
        )
