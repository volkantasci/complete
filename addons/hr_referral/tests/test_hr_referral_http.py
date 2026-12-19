# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from odoo import Command
from odoo.tests import tagged
from odoo.tests.common import HttpCase


@tagged("post_install", "-at_install")
class TestHrReferralWebsite(HttpCase):
    @classmethod
    def _make_referrer(cls, login):
        company = cls.env.company
        return (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .sudo()
            .create(
                {
                    "name": login,
                    "login": login,
                    "email": f"{login}@example.com",
                    "company_id": company.id,
                    "company_ids": [Command.set([company.id])],
                    "group_ids": [
                        Command.set(
                            [
                                cls.env.ref("base.group_user").id,
                                cls.env.ref(
                                    "hr_referral.group_hr_recruitment_referral_user"
                                ).id,
                            ]
                        )
                    ],
                }
            )
        )

    def test_jobs_list_and_detail_referral_session(self):
        company = self.env.company
        job = self.env["hr.job"].create(
            {
                "name": "D8 HTTP Referral Job",
                "company_id": company.id,
                "is_published": True,
            }
        )
        referrer = self._make_referrer("d8_http_referrer")
        self.authenticate(None, None)
        response = self.url_open(f"/jobs?utm_reference=res.users,{referrer.id}")
        self.assertEqual(response.status_code, 200)
        response = self.url_open(
            "/website/form/hr.applicant",
            data={
                "partner_name": "D8 HTTP Candidate",
                "email_from": "http.candidate@example.com",
                "partner_phone": "12345678",
                "job_id": job.id,
            },
        )
        self.assertEqual(response.status_code, 200)
        applicant = self.env["hr.applicant"].browse(response.json().get("id"))
        self.assertTrue(applicant.exists())
        self.assertEqual(applicant.ref_user_id, referrer)
        self.assertEqual(
            applicant.source_id, self.env.ref("utm.utm_source_referral")
        )

        referrer2 = self._make_referrer("d8_http_referrer_two")
        job_url = job.website_url or f"/jobs/{job.id}"
        response = self.url_open(f"{job_url}?utm_reference=res.users,{referrer2.id}")
        self.assertEqual(response.status_code, 200)
        response = self.url_open(
            "/website/form/hr.applicant",
            data={
                "partner_name": "D8 HTTP Candidate Two",
                "email_from": "http.candidate2@example.com",
                "partner_phone": "12345679",
                "job_id": job.id,
            },
        )
        self.assertEqual(response.status_code, 200)
        applicant2 = self.env["hr.applicant"].browse(response.json().get("id"))
        self.assertTrue(applicant2.exists())
        self.assertEqual(applicant2.ref_user_id, referrer2)
        self.assertEqual(
            applicant2.source_id, self.env.ref("utm.utm_source_referral")
        )
