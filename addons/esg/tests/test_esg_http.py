# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import Command
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestEsgHttp(HttpCase):
    @classmethod
    def _user(cls, login, groups, password="esg-http-pass"):
        company = cls.env.company
        return (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .sudo()
            .create(
                {
                    "name": login,
                    "login": login,
                    "password": password,
                    "email": f"{login}@example.com",
                    "company_id": company.id,
                    "company_ids": [Command.set([company.id])],
                    "group_ids": [Command.set([cls.env.ref(g).id for g in groups])],
                }
            )
        )

    def test_01_pdf_export_dashboard_and_forbidden_user(self):
        manager = self._user(
            "esg_http_manager",
            [
                "base.group_user",
                "esg.esg_group_manager",
                "account.group_account_invoice",
                "survey.group_survey_user",
            ],
        )
        self._user("esg_http_plain", ["base.group_user"])
        report = self.env["esg.report"].create(
            {
                "title": "HTTP Disclosure Report",
                "report_type": "vsme_basic",
                "company_id": self.env.company.id,
                "responsible_user_ids": [Command.set([manager.id])],
            }
        )
        article = report.knowledge_article_id
        self.authenticate("esg_http_manager", "esg-http-pass")
        response = self.url_open(f"/esg/article/{article.id}/esg_report")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Content-Type"), "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": {},
            "id": 1,
        }
        dashboard = self.url_open(
            "/esg/dashboard",
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(dashboard.status_code, 200)
        result = dashboard.json().get("result") or {}
        self.assertIn("collect_emissions_box", result)
        self.assertIn("carbon_analytics_box", result)
        self.assertIn("actions_box", result)
        collect_chart = result["collect_emissions_box"]["chart"]
        analytics_chart = result["carbon_analytics_box"]["chart"]
        self.assertEqual(collect_chart["type"], "bar")
        self.assertIsInstance(collect_chart["data"], dict)
        self.assertIn("labels", collect_chart["data"])
        self.assertIn("datasets", collect_chart["data"])
        self.assertIsInstance(collect_chart["options"], dict)
        self.assertEqual(analytics_chart["type"], "line")
        self.assertIsInstance(analytics_chart["data"], dict)
        self.assertIn("labels", analytics_chart["data"])
        self.assertIn("datasets", analytics_chart["data"])
        self.assertIsInstance(analytics_chart["options"], dict)
        self.authenticate("esg_http_plain", "esg-http-pass")
        forbidden = self.url_open(f"/esg/article/{article.id}/esg_report")
        self.assertEqual(forbidden.status_code, 403)
