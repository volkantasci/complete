# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import json

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestVoipHttpEndpoints(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.demo_provider = cls.env.ref("voip.default_voip_provider", raise_if_not_found=False)
        if not cls.demo_provider:
            cls.demo_provider = cls.env["voip.provider"].create(
                {
                    "name": "HTTP Test Demo",
                    "mode": "demo",
                    "recording_enabled": True,
                    "recording_policy_option": "user",
                }
            )
        cls.admin_user = cls.env.ref("base.user_admin")
        cls.admin_user.voip_provider_id = cls.demo_provider

    def _json_rpc(self, path, params):
        payload = {"jsonrpc": "2.0", "method": "call", "params": params, "id": 1}
        resp = self.url_open(
            path,
            data=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertNotIn("error", body)
        return body.get("result")

    def test_phone_number_parse_and_country_switch_endpoints(self):
        """A3: /voip/parse_phone_number and /voip/update_country_code extract & rewrite prefixes."""
        self.authenticate("admin", "admin")

        parsed = self._json_rpc(
            "/voip/parse_phone_number",
            {"data": {"phone_number": "+32 2 555 0199", "iso": "US", "itu": 1}},
        )
        self.assertEqual(parsed["storeData"]["code"], "BE")
        self.assertEqual(parsed["storeData"]["phone_code"], 32)

        switched = self._json_rpc(
            "/voip/update_country_code",
            {
                "data": {"phone_number": "+32 2 555 0199", "iso": "BE", "itu": 32},
                "target_country_data": {"iso": "FR", "itu": 33},
            },
        )
        self.assertTrue(switched["phone_number"].startswith("+33"))
        self.assertEqual(switched["phone_number"].count("+"), 1)
        self.assertNotIn("+32", switched["phone_number"])

        # Regression for F3: US +1 number switched to France +33 strips +1 cleanly
        us_to_fr = self._json_rpc(
            "/voip/update_country_code",
            {
                "data": {"phone_number": "+1 415 555 0101", "iso": "US", "itu": 1},
                "target_country_data": {"iso": "FR", "itu": 33},
            },
        )
        self.assertTrue(us_to_fr["phone_number"].startswith("+33"))
        self.assertEqual(us_to_fr["phone_number"].count("+"), 1)
        self.assertNotIn("+1", us_to_fr["phone_number"])
        self.assertIn("415", us_to_fr["phone_number"])

    def test_recording_upload_endpoint_validation(self):
        """A5: /voip/upload_recording validates duration (<3m), MIME type, and call ownership."""
        self.authenticate("admin", "admin")

        admin_call = self.env["voip.call"].create(
            {
                "phone_number": "+1 415 555 0177",
                "direction": "outgoing",
                "state": "ongoing",
                "is_production": False,
                "user_id": self.admin_user.id,
            }
        )
        other_user = self.env["res.users"].create(
            {
                "name": "Other VoIP User",
                "login": "voip_other_upload_user",
                "email": "other_upload@example.com",
                "group_ids": [(6, 0, [self.env.ref("base.group_user").id])],
            }
        )
        foreign_call = self.env["voip.call"].create(
            {
                "phone_number": "+1 415 555 0188",
                "direction": "outgoing",
                "state": "ongoing",
                "is_production": False,
                "user_id": other_user.id,
            }
        )

        # Valid audio clip (< 3 minutes)
        wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
        ok_resp = self.url_open(
            f"/voip/upload_recording/{admin_call.id}",
            data={"csrf_token": self.csrf_token(), "start_ms": "0", "end_ms": "5000"},
            files={"ufile": ("clip.wav", wav_bytes, "audio/wav")},
        )
        self.assertEqual(ok_resp.status_code, 200)
        ok_data = ok_resp.json()
        self.assertTrue(ok_data.get("artifact_id"))
        self.assertTrue(admin_call.has_recording)

        # Reject clip exceeding 3 minutes (180_000 ms)
        long_resp = self.url_open(
            f"/voip/upload_recording/{admin_call.id}",
            data={"csrf_token": self.csrf_token(), "start_ms": "0", "end_ms": "240000"},
            files={"ufile": ("long.wav", wav_bytes, "audio/wav")},
        )
        self.assertEqual(long_resp.status_code, 400)

        # Reject non-audio payload
        bad_mime = self.url_open(
            f"/voip/upload_recording/{admin_call.id}",
            data={"csrf_token": self.csrf_token(), "start_ms": "6000", "end_ms": "9000"},
            files={"ufile": ("notes.txt", b"hello world", "text/plain")},
        )
        self.assertIn(bad_mime.status_code, (400, 415))

        # Reject uploading onto another user's call
        foreign_resp = self.url_open(
            f"/voip/upload_recording/{foreign_call.id}",
            data={"csrf_token": self.csrf_token(), "start_ms": "0", "end_ms": "3000"},
            files={"ufile": ("clip.wav", wav_bytes, "audio/wav")},
        )
        self.assertEqual(foreign_resp.status_code, 403)
