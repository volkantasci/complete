# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import hashlib
import hmac
import json

from odoo.tests.common import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestWhatsAppMessagingAndWebhooks(HttpCase):
    def setUp(self):
        super().setUp()
        self.account = self.env["whatsapp.account"].create(
            {
                "name": "Webhook Sandbox Account",
                "app_uid": "770011",
                "app_secret": "wh_hmac_secret_2026",
                "account_uid": "770022",
                "phone_uid": "770033",
                "token": "wh_sandbox_token",
                "is_sandbox": True,
                "notify_user_ids": [(6, 0, [self.env.ref("base.user_admin").id])],
            }
        )
        self.tpl = self.env["whatsapp.template"].create(
            {
                "name": "Webhook Test Template",
                "wa_account_id": self.account.id,
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "status": "approved",
                "quality": "green",
                "body": "Hello {{1}}, ref {{2}}.",
            }
        )
        for var in self.tpl.variable_ids:
            if var.name == "{{1}}":
                var.write({"field_type": "field", "field_name": "name", "demo_value": "Guest"})
            elif var.name == "{{2}}":
                var.write({"field_type": "free_text", "demo_value": "REF-DEFAULT"})

    def _signed_post(self, payload, secret=None):
        raw = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if secret is not None:
            sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
            headers["X-Hub-Signature-256"] = f"sha256={sig}"
        return self.url_open("/whatsapp/webhook/", data=raw, headers=headers)

    def test_a16_composer_single_batch_dedup_and_sample_fallback(self):
        p1 = self.env["res.partner"].create({"name": "Alice WA", "phone": "+1 650 555 0101"})
        p2 = self.env["res.partner"].create({"name": "Alice WA", "phone": "+1 650 555 0101"})
        p_bad = self.env["res.partner"].create({"name": "Bad Phone", "phone": "abc"})

        # Single send dispatches immediately with sample fallback for blank free text
        comp_single = (
            self.env["whatsapp.composer"]
            .with_context(active_model="res.partner", active_id=p1.id, active_ids=[p1.id])
            .create({"wa_template_id": self.tpl.id})
        )
        msgs = comp_single._send_whatsapp_template()
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs.state, "sent")
        self.assertIn("REF-DEFAULT", msgs.mail_message_id.body)

        # Batch send queues valid, flags invalid phone_invalid, cancels duplicate identical payload
        comp_batch = (
            self.env["whatsapp.composer"]
            .with_context(
                active_model="res.partner",
                active_ids=[p1.id, p2.id, p_bad.id],
            )
            .create({"wa_template_id": self.tpl.id, "batch_mode": True})
        )
        batch_msgs = comp_batch._send_whatsapp_template()
        states = sorted(batch_msgs.mapped("state"))
        self.assertEqual(states, ["cancel", "error", "outgoing"])
        err_msg = batch_msgs.filtered(lambda m: m.state == "error")
        self.assertEqual(err_msg.failure_type, "phone_invalid")

    def test_a17_webhook_verify_challenge_and_hmac_rejection(self):
        # Matching verify token -> HTTP 200 with challenge
        ok = self.url_open(
            f"/whatsapp/webhook/?hub.mode=subscribe&hub.verify_token={self.account.webhook_verify_token}&hub.challenge=CHALLENGE_99"
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.text, "CHALLENGE_99")

        # Mismatched verify token -> HTTP 403
        bad = self.url_open(
            "/whatsapp/webhook/?hub.mode=subscribe&hub.verify_token=WRONG&hub.challenge=NO"
        )
        self.assertEqual(bad.status_code, 403)

        # POST without valid HMAC signature -> HTTP 403
        payload = {"entry": [{"id": self.account.account_uid, "changes": []}]}
        no_sig = self._signed_post(payload, secret=None)
        self.assertEqual(no_sig.status_code, 403)
        wrong_sig = self._signed_post(payload, secret="wrong_secret")
        self.assertEqual(wrong_sig.status_code, 403)

    def test_a18_a19_inbound_channel_status_and_opt_out_blocklist(self):
        # 1. Signed inbound message opens Discuss channel & 24h window
        inbound_payload = {
            "entry": [
                {
                    "id": self.account.account_uid,
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": self.account.phone_uid},
                                "contacts": [
                                    {"wa_id": "16505550199", "profile": {"name": "Nora Client"}}
                                ],
                                "messages": [
                                    {
                                        "id": "wamid.inbound.001",
                                        "from": "16505550199",
                                        "type": "text",
                                        "text": {"body": "Hello from WhatsApp!"},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ]
        }
        resp = self._signed_post(inbound_payload, secret=self.account.app_secret)
        self.assertEqual(resp.status_code, 200)

        ch = self.env["discuss.channel"].search(
            [("channel_type", "=", "whatsapp"), ("whatsapp_number", "=", "16505550199")],
            limit=1,
        )
        self.assertTrue(ch)
        self.assertTrue(ch.whatsapp_channel_active)
        self.assertTrue(ch.whatsapp_partner_id)

        # 2. Outbound reply inside active window + signed delivered/read status webhook
        out_mail = ch.message_post(body="Reply from agent")
        out_wa = out_mail.wa_message_ids[:1]
        self.assertEqual(out_wa.state, "sent")
        self.assertTrue(out_wa.msg_uid)

        status_payload = {
            "entry": [
                {
                    "id": self.account.account_uid,
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": self.account.phone_uid},
                                "statuses": [{"id": out_wa.msg_uid, "status": "read"}],
                            },
                        }
                    ],
                }
            ]
        }
        resp_st = self._signed_post(status_payload, secret=self.account.app_secret)
        self.assertEqual(resp_st.status_code, 200)
        out_wa.invalidate_recordset(["state"])
        self.assertEqual(out_wa.state, "read")

        # 3. Inbound STOP adds to phone.blacklist (A19); non-opt-out removes it
        stop_payload = {
            "entry": [
                {
                    "id": self.account.account_uid,
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": self.account.phone_uid},
                                "messages": [
                                    {
                                        "id": "wamid.inbound.stop",
                                        "from": "16505550199",
                                        "type": "text",
                                        "text": {"body": "STOP!"},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ]
        }
        self.assertEqual(
            self._signed_post(stop_payload, secret=self.account.app_secret).status_code, 200
        )
        self.assertTrue(
            self.env["phone.blacklist"].search_count(
                [("number", "=", "+16505550199"), ("active", "=", True)]
            )
        )

        # Resume message removes blacklist
        resume_payload = {
            "entry": [
                {
                    "id": self.account.account_uid,
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "metadata": {"phone_number_id": self.account.phone_uid},
                                "messages": [
                                    {
                                        "id": "wamid.inbound.resume",
                                        "from": "16505550199",
                                        "type": "text",
                                        "text": {"body": "Please continue updates"},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ]
        }
        self.assertEqual(
            self._signed_post(resume_payload, secret=self.account.app_secret).status_code, 200
        )
        self.assertFalse(
            self.env["phone.blacklist"].search_count(
                [("number", "=", "+16505550199"), ("active", "=", True)]
            )
        )

        # 4. Adding to WhatsApp Blocklist marks channel blocked
        self.env["whatsapp.blocklist"].create(
            {"number": "+16505550199", "wa_account_id": self.account.id}
        )
        ch.invalidate_recordset(["whatsapp_channel_blocked"])
        self.assertTrue(ch.whatsapp_channel_blocked)
