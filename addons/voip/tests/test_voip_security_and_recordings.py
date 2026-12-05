# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, RedirectWarning, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestVoipSecurityAndRecordings(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group_user = cls.env.ref("base.group_user")
        group_officer = cls.env.ref("voip.group_voip_officer")
        group_admin = cls.env.ref("voip.group_voip_admin")

        cls.user_a = cls.env["res.users"].create(
            {
                "name": "VoIP Agent A",
                "login": "voip_agent_a",
                "email": "agent_a@example.com",
                "group_ids": [(6, 0, [group_user.id])],
            }
        )
        cls.user_b = cls.env["res.users"].create(
            {
                "name": "VoIP Agent B",
                "login": "voip_agent_b",
                "email": "agent_b@example.com",
                "group_ids": [(6, 0, [group_user.id])],
            }
        )
        cls.user_officer = cls.env["res.users"].create(
            {
                "name": "VoIP Officer",
                "login": "voip_officer_test",
                "email": "officer@example.com",
                "group_ids": [(6, 0, [group_user.id, group_officer.id])],
            }
        )
        cls.user_admin = cls.env["res.users"].create(
            {
                "name": "VoIP Admin",
                "login": "voip_admin_test",
                "email": "admin@example.com",
                "group_ids": [(6, 0, [group_user.id, group_admin.id])],
            }
        )

    def test_provider_validation_and_recording_policy_toggle(self):
        """A5: Production providers enforce ws_server/pbx_ip; recording toggle maps cleanly."""
        Provider = self.env["voip.provider"]
        with self.assertRaises(ValidationError):
            Provider.create({"name": "Incomplete Prod", "mode": "prod"})

        prod = Provider.create(
            {
                "name": "Self-Hosted Asterisk",
                "mode": "prod",
                "ws_server": "wss://pbx.example.com:8089/ws",
                "pbx_ip": "pbx.example.com",
                "recording_policy": "disabled",
            }
        )
        self.assertFalse(prod.recording_enabled)

        # Enabling recording in prod without cloud storage triggers RedirectWarning
        with self.assertRaises(RedirectWarning):
            prod.recording_enabled = True

        # Demo mode allows recording policy toggles freely
        demo = Provider.create(
            {
                "name": "Sandbox Demo",
                "mode": "demo",
                "recording_policy": "disabled",
            }
        )
        demo.recording_enabled = True
        self.assertEqual(demo.recording_policy, "always")
        demo.recording_policy_option = "user"
        self.assertEqual(demo.recording_policy, "user")
        demo.recording_enabled = False
        self.assertEqual(demo.recording_policy, "disabled")

    def test_rbac_call_isolation_and_provider_permissions(self):
        """A5: Users see only own calls; Officers see all calls; only Admins write providers."""
        Call = self.env["voip.call"]
        call_a = Call.sudo().create(
            {
                "phone_number": "+1 415 555 0111",
                "direction": "outgoing",
                "state": "terminated",
                "duration": 30,
                "user_id": self.user_a.id,
            }
        )
        call_b = Call.sudo().create(
            {
                "phone_number": "+1 415 555 0222",
                "direction": "outgoing",
                "state": "terminated",
                "duration": 45,
                "user_id": self.user_b.id,
            }
        )

        # Agent A sees call_a, not call_b
        visible_a = Call.with_user(self.user_a).search([("id", "in", [call_a.id, call_b.id])])
        self.assertEqual(visible_a, call_a)

        # Officer sees both calls
        visible_officer = Call.with_user(self.user_officer).search(
            [("id", "in", [call_a.id, call_b.id])]
        )
        self.assertEqual(visible_officer, call_a | call_b)

        # Regular user & Officer cannot create/write providers; Admin can
        with self.assertRaises(AccessError):
            self.env["voip.provider"].with_user(self.user_a).create(
                {"name": "Unauthorized", "mode": "demo"}
            )
        with self.assertRaises(AccessError):
            self.env["voip.provider"].with_user(self.user_officer).create(
                {"name": "Unauthorized Officer", "mode": "demo"}
            )
        admin_prov = (
            self.env["voip.provider"]
            .with_user(self.user_admin)
            .create({"name": "Admin Demo PBX", "mode": "demo"})
        )
        self.assertTrue(admin_prov.exists())

        # A5: Non-administrator cannot assign a Demo-mode provider in preferences
        with self.assertRaises(AccessError):
            self.user_a.with_user(self.user_a).write({"voip_provider_id": admin_prov.id})

    def test_demo_recording_gc_preserves_production_recordings(self):
        """A5/R10: _gc_demo_recordings removes demo recordings >24h and keeps prod recordings."""
        Call = self.env["voip.call"]
        demo_call = Call.create(
            {
                "phone_number": "+1 415 555 0333",
                "direction": "outgoing",
                "state": "terminated",
                "duration": 15,
                "is_production": False,
                "user_id": self.env.uid,
            }
        )
        prod_call = Call.create(
            {
                "phone_number": "+1 415 555 0444",
                "direction": "outgoing",
                "state": "terminated",
                "duration": 15,
                "is_production": True,
                "user_id": self.env.uid,
            }
        )
        att_demo = self.env["ir.attachment"].create(
            {
                "name": "demo_rec.wav",
                "raw": b"RIFF0000WAVE",
                "mimetype": "audio/wav",
            }
        )
        att_prod = self.env["ir.attachment"].create(
            {
                "name": "prod_rec.wav",
                "raw": b"RIFF0000WAVE",
                "mimetype": "audio/wav",
            }
        )
        art_demo = self.env["mail.call.artifact"].create(
            {
                "voip_call_id": demo_call.id,
                "media_id": att_demo.id,
                "start_ms": 0,
                "end_ms": 15000,
                "recording_upload_pending": False,
            }
        )
        art_prod = self.env["mail.call.artifact"].create(
            {
                "voip_call_id": prod_call.id,
                "media_id": att_prod.id,
                "start_ms": 0,
                "end_ms": 15000,
                "recording_upload_pending": False,
            }
        )
        self.assertTrue(demo_call.has_recording)
        self.assertTrue(prod_call.has_recording)

        old_ts = fields.Datetime.now() - timedelta(hours=30)
        self.env.cr.execute(
            "UPDATE mail_call_artifact SET create_date = %s WHERE id IN %s",
            [old_ts, tuple((art_demo | art_prod).ids)],
        )
        self.env.invalidate_all()

        self.env["mail.call.artifact"]._gc_demo_recordings()
        self.assertFalse(art_demo.exists())
        self.assertTrue(art_prod.exists())
