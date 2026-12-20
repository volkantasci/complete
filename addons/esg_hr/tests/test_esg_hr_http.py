# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo import Command
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestEsgHrHttp(HttpCase):
    @classmethod
    def _employee(cls, name, sex, wage):
        employee = cls.env["hr.employee"].with_company(cls.company).create(
            {
                "name": name,
                "company_id": cls.company.id,
                "sex": sex,
            }
        )
        employee.version_id.write({"wage": wage})
        return employee

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({"name": "ESG HR HTTP Company"})
        cls._employee("HTTP Male Employee", "male", 5200.0)
        cls._employee("HTTP Female Employee", "female", 2600.0)
        cls.env.flush_all()

    def _user(self, login, groups, password="esg-hr-pass"):
        return (
            self.env["res.users"]
            .with_context(no_reset_password=True)
            .sudo()
            .create(
                {
                    "name": login,
                    "login": login,
                    "password": password,
                    "email": f"{login}@example.com",
                    "company_id": self.company.id,
                    "company_ids": [Command.set([self.company.id])],
                    "group_ids": [Command.set([self.env.ref(g).id for g in groups])],
                }
            )
        )

    def _dashboard(self):
        payload = {"jsonrpc": "2.0", "method": "call", "params": {}, "id": 1}
        response = self.url_open(
            "/esg/dashboard",
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 200)
        return response.json().get("result") or {}

    def test_01_dashboard_sex_parity_box_for_hr_users(self):
        self._user(
            "esg_hr_http_officer",
            [
                "base.group_user",
                "esg.esg_group_user",
                "hr.group_hr_user",
            ],
        )
        self._user(
            "esg_hr_http_plain",
            [
                "base.group_user",
                "esg.esg_group_user",
            ],
        )
        self.authenticate("esg_hr_http_officer", "esg-hr-pass")
        data = self._dashboard()
        box = data.get("sex_parity_box")
        self.assertTrue(box)
        self.assertEqual(box["labels"], ["Female", "Male", "None"])
        self.assertEqual(sum(box["values"]), 2)
        chart = box["chart"]
        self.assertEqual(chart["type"], "pie")
        self.assertEqual(chart["data"]["labels"], box["labels"])
        self.assertEqual(chart["data"]["datasets"][0]["data"], box["values"])
        self.assertTrue(chart["options"]["responsive"])
        self.assertFalse(chart["options"]["maintainAspectRatio"])
        self.assertIn("legend", chart["options"]["plugins"])
        self.assertEqual(box["pay_gap"], 50.0)
        self.assertIn("%", box["pay_gap_display"])
        for key in ("collect_emissions_box", "carbon_analytics_box", "actions_box"):
            self.assertIn(key, data)

        self.authenticate("esg_hr_http_plain", "esg-hr-pass")
        plain_data = self._dashboard()
        self.assertNotIn("sex_parity_box", plain_data)
