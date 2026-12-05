# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
from datetime import UTC, datetime, timedelta

from odoo.tests.common import HttpCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestFrontdeskKiosk(HttpCase):
    def setUp(self):
        super().setUp()
        self.dept = self.env["hr.department"].create({"name": "Design Studio"})
        self.host_ok = self.env["hr.employee"].create(
            {
                "name": "Astrid KioskHost",
                "work_email": "astrid@example.com",
                "job_title": "Lead Architect",
                "department_id": self.dept.id,
                "company_id": self.env.company.id,
            }
        )
        self.host_no_contact = self.env["hr.employee"].create(
            {
                "name": "Hidden NoContact",
                "work_email": False,
                "work_phone": False,
                "department_id": self.dept.id,
                "company_id": self.env.company.id,
            }
        )
        self.station = self.env["frontdesk.frontdesk"].create(
            {
                "name": "HTTP Kiosk Desk",
                "responsible_ids": [(6, 0, [self.env.ref("base.user_admin").id])],
                "host_selection": True,
                "self_check_in": True,
                "authenticate_guest": True,
                "ask_email": True,
                "ask_phone": True,
                "ask_company": True,
            }
        )

    def _jsonrpc(self, path, params):
        resp = self.url_open(
            path,
            data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params, "id": 1}),
            headers={"Content-Type": "application/json"},
        )
        return resp.status_code, resp.json()

    def test_a7_host_search_domain_validation_and_token_guard(self):
        # Invalid station token -> HTTP 404
        bad_resp = self.url_open(f"/kiosk/{self.station.id}/invalid-token-xyz")
        self.assertEqual(bad_resp.status_code, 404)

        # Valid permanent kiosk page -> HTTP 200
        ok_resp = self.url_open(f"/kiosk/{self.station.id}/{self.station.access_token}")
        self.assertEqual(ok_resp.status_code, 200)
        self.assertIn("HTTP Kiosk Desk", ok_resp.text)

        # Allowed domain (department_id = & display_name ilike) returns eligible host only
        code, body = self._jsonrpc(
            f"/frontdesk/{self.station.id}/{self.station.access_token}/hosts_infos",
            {
                "domain": [
                    ["department_id", "=", self.dept.id],
                    ["display_name", "ilike", "Astrid"],
                ],
                "limit": 16,
                "offset": 0,
            },
        )
        self.assertEqual(code, 200)
        hosts = body["result"]["hosts"]
        self.assertEqual(len(hosts), 1)
        self.assertEqual(hosts[0]["name"], "Astrid KioskHost")
        self.assertEqual(hosts[0]["job_title"], "Lead Architect")

        # Employee without work_email/work_phone is excluded
        code, body_all = self._jsonrpc(
            f"/frontdesk/{self.station.id}/{self.station.access_token}/hosts_infos",
            {"domain": [["department_id", "=", self.dept.id]]},
        )
        self.assertEqual(code, 200)
        names = [h["name"] for h in body_all["result"]["hosts"]]
        self.assertIn("Astrid KioskHost", names)
        self.assertNotIn("Hidden NoContact", names)

        # Disallowed domain field raises JSON-RPC error
        with mute_logger("odoo.http"):
            code, body_err = self._jsonrpc(
                f"/frontdesk/{self.station.id}/{self.station.access_token}/hosts_infos",
                {"domain": [["work_email", "ilike", "@"]]},
            )
        self.assertEqual(code, 200)
        self.assertIn("error", body_err)

    def test_a8_mobile_hmac_token_valid_and_expired_page(self):
        code, body = self._jsonrpc(
            f"/kiosk/{self.station.id}/get_tmp_code/{self.station.access_token}",
            {},
        )
        self.assertEqual(code, 200)
        digest, ts = body["result"]
        self.assertEqual(len(digest), 64)

        # Fresh mobile token renders kiosk page
        resp_valid = self.url_open(f"/kiosk/{self.station.id}/mobile/{digest}{ts}")
        self.assertEqual(resp_valid.status_code, 200)
        self.assertIn("HTTP Kiosk Desk", resp_valid.text)
        self.assertNotIn("QR Code Expired", resp_valid.text)

        # Expired (>1h) token renders QR Expiration page
        old_ts = (datetime.now(UTC) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        resp_expired = self.url_open(f"/kiosk/{self.station.id}/mobile/{digest}{old_ts}")
        self.assertEqual(resp_expired.status_code, 200)
        self.assertIn("QR Code Expired", resp_expired.text)

        # Tampered HMAC renders QR Expiration page
        bad_digest = "0" * 64
        resp_tampered = self.url_open(f"/kiosk/{self.station.id}/mobile/{bad_digest}{ts}")
        self.assertEqual(resp_tampered.status_code, 200)
        self.assertIn("QR Code Expired", resp_tampered.text)
