# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWhatsAppTemplates(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        admin_user = cls.env.ref("base.user_admin")
        cls.account = cls.env["whatsapp.account"].create(
            {
                "name": "Test Sandbox WA",
                "app_uid": "900100",
                "app_secret": "test_secret_abc",
                "account_uid": "900200",
                "phone_uid": "900300",
                "token": "test_token_xyz",
                "is_sandbox": True,
                "notify_user_ids": [(6, 0, [admin_user.id])],
            }
        )
        cls.wa_admin_group = cls.env.ref("whatsapp.group_whatsapp_admin")
        cls.wa_admin_user = cls.env["res.users"].create(
            {
                "name": "WA Admin NonSys",
                "login": "wa_admin_nonsys",
                "email": "wa_admin@example.com",
                "group_ids": [(6, 0, [cls.wa_admin_group.id])],
            }
        )

    def test_a13_sandbox_credentials_and_template_sync(self):
        self.assertEqual(len(self.account.webhook_verify_token or ""), 8)
        self.assertTrue((self.account.callback_url or "").endswith("/whatsapp/webhook"))
        notif = self.account.button_test_connection()
        self.assertEqual(notif["params"]["type"], "success")
        self.assertTrue(self.account.phone_number)

        pending_tpl = self.env["whatsapp.template"].create(
            {
                "name": "Pending Sync Check",
                "wa_account_id": self.account.id,
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "status": "pending",
                "body": "Hello {{1}}, checking sync.",
            }
        )
        self.account.button_sync_whatsapp_account_templates()
        self.assertEqual(pending_tpl.status, "approved")
        self.assertEqual(pending_tpl.quality, "green")

    def test_a14_variable_auto_generation_limits_and_safe_field_guard(self):
        tpl = self.env["whatsapp.template"].create(
            {
                "name": "Delivery Alert",
                "wa_account_id": self.account.id,
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "header_type": "text",
                "header_text": "Delivery update for {{1}}",
                "body": "Hi {{1}}, order {{2}} arrives {{3}}.",
                "button_ids": [
                    (0, 0, {"sequence": 1, "button_type": "quick_reply", "name": "Confirm"}),
                    (
                        0,
                        0,
                        {
                            "sequence": 2,
                            "button_type": "url",
                            "url_type": "dynamic",
                            "name": "Track",
                            "website_url": "https://example.com/t/{{1}}",
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "sequence": 3,
                            "button_type": "phone_number",
                            "name": "Call",
                            "call_number": "+1 555 234 5678",
                        },
                    ),
                ],
            }
        )
        self.assertEqual(len(tpl.variable_ids), 5)
        labels = set(tpl.variable_ids.mapped("display_label"))
        self.assertEqual(
            labels,
            {"Header", "Body - {{1}}", "Body - {{2}}", "Body - {{3}}", "Button - Track"},
        )

        # Skipping positional placeholder {{2}} raises ValidationError
        with self.assertRaises(ValidationError):
            self.env["whatsapp.template"].create(
                {
                    "name": "Gap Placeholder",
                    "wa_account_id": self.account.id,
                    "body": "Hello {{1}} and {{3}}.",
                }
            )

        # Exceeding 1 Call Number button raises ValidationError
        with self.assertRaises(ValidationError):
            tpl.write(
                {
                    "button_ids": [
                        (
                            0,
                            0,
                            {
                                "button_type": "phone_number",
                                "name": "Call 2",
                                "call_number": "+1 555 000 1111",
                            },
                        )
                    ]
                }
            )

        # Non-System Admin assigning unsafe model field raises AccessError
        body_var = tpl.variable_ids.filtered(lambda v: v.line_type == "body")[:1]
        with self.assertRaises(AccessError):
            body_var.with_user(self.wa_admin_user).write(
                {"field_type": "field", "field_name": "signup_token"}
            )

    def test_a15_submit_allow_multi_reset_and_a21_server_action_lock(self):
        tpl = self.env["whatsapp.template"].create(
            {
                "name": "Approval Multi Flow",
                "wa_account_id": self.account.id,
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "body": "Order {{1}} confirmed.",
            }
        )
        tpl.button_submit_template()
        self.assertEqual(tpl.status, "approved")
        self.assertTrue(tpl.wa_template_uid)

        tpl.button_create_action()
        self.assertTrue(tpl.has_action)
        self.assertTrue(tpl.wa_action_id)

        tpl.button_delete_action()
        self.assertFalse(tpl.has_action)

        # Link to Server Action (A21) -> locks model change & queues cron send
        srv = self.env["ir.actions.server"].create(
            {
                "name": "Auto WA Partner",
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "state": "whatsapp",
                "wa_template_id": tpl.id,
            }
        )
        with self.assertRaises(UserError):
            tpl.write({"model_id": self.env["ir.model"]._get_id("res.users")})

        partner = self.env["res.partner"].create(
            {"name": "Auto Partner", "phone": "+1 555 222 3344"}
        )
        srv._run_action_whatsapp_multi({"records": partner})
        queued = self.env["whatsapp.message"].search(
            [("wa_template_id", "=", tpl.id), ("state", "=", "outgoing")]
        )
        self.assertTrue(queued)

        tpl.button_reset_to_draft()
        self.assertEqual(tpl.status, "draft")

    def test_a20_interactive_constraints_and_window_guard(self):
        # Consecutive sections forbidden
        with self.assertRaises(ValidationError):
            self.env["whatsapp.interactive"].create(
                {
                    "name": "Bad Sections",
                    "interactive_type": "list",
                    "body": "Choose:",
                    "button_ids": [
                        (0, 0, {"sequence": 1, "button_type": "section", "name": "Sec 1"}),
                        (0, 0, {"sequence": 2, "button_type": "section", "name": "Sec 2"}),
                        (0, 0, {"sequence": 3, "button_type": "question", "name": "Opt 1"}),
                    ],
                }
            )

        # Media header forbidden for list type
        with self.assertRaises(ValidationError):
            self.env["whatsapp.interactive"].create(
                {
                    "name": "Bad Header",
                    "interactive_type": "list",
                    "header_type": "image",
                    "body": "Choose:",
                    "button_ids": [
                        (0, 0, {"sequence": 1, "button_type": "question", "name": "Opt 1"}),
                    ],
                }
            )

        valid_inter = self.env["whatsapp.interactive"].create(
            {
                "name": "Valid Menu",
                "interactive_type": "button",
                "header_type": "text",
                "header_text": "Quick Choice",
                "body": "Pick one:",
                "button_ids": [
                    (0, 0, {"sequence": 1, "button_type": "quick_reply", "name": "Yes"}),
                    (0, 0, {"sequence": 2, "button_type": "quick_reply", "name": "No"}),
                ],
            }
        )
        expired_ch = self.env["discuss.channel"].create(
            {
                "name": "Expired WA",
                "channel_type": "whatsapp",
                "whatsapp_number": "15551112233",
                "wa_account_id": self.account.id,
            }
        )
        comp = self.env["whatsapp.interactive.composer"].create(
            {
                "discuss_channel_id": expired_ch.id,
                "wa_interactive_id": valid_inter.id,
            }
        )
        with self.assertRaises(UserError):
            comp.action_send_whatsapp_interactive()
