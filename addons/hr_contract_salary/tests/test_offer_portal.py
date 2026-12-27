# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from urllib.parse import quote

from odoo import Command, fields
from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestSalaryOfferPortal(HttpCase):
    def test_a60_public_offer_with_employee_user_redirects_to_login(self):
        """A60/R34: a logged-out visitor is redirected to login before any offer payload."""
        user = self.env["res.users"].create({
            "name": "Offer Employee User",
            "login": "offer_employee_user_r1",
            "email": "offer.employee.r1@example.test",
            "group_ids": [Command.set([self.env.ref("base.group_user").id])],
        })
        employee = self.env["hr.employee"].create({
            "name": "Offer Employee A60",
            "user_id": user.id,
            "company_id": self.env.company.id,
        })
        offer = self.env["hr.contract.salary.offer"].create({
            "employee_id": employee.id,
            "company_id": self.env.company.id,
            "salary_amount": 4200.0,
            "contract_start_date": fields.Date.today(),
        })
        path = (
            f"/salary_package/simulation/offer/{offer.id}"
            f"?token={offer.access_token}"
        )
        self.authenticate(None, None)
        response = self.url_open(path, allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        location = response.headers.get("Location", "")
        self.assertIn("/web/login", location)
        self.assertIn("redirect=", location)
        self.assertIn(quote(path, safe="/"), location)
        self.assertNotIn("salary_package_payload", response.text)
        # Applicant offer (no employee user) stays public as baseline
        applicant = self.env["hr.applicant"].create({"partner_name": "A60 Applicant"})
        applicant_offer = self.env["hr.contract.salary.offer"].create({
            "applicant_id": applicant.id,
            "company_id": self.env.company.id,
            "salary_amount": 3800.0,
            "contract_start_date": fields.Date.today(),
        })
        applicant_path = (
            f"/salary_package/simulation/offer/{applicant_offer.id}"
            f"?token={applicant_offer.access_token}"
        )
        applicant_resp = self.url_open(applicant_path, allow_redirects=False)
        self.assertEqual(applicant_resp.status_code, 200)
        self.assertIn("salary_package_payload", applicant_resp.text)
