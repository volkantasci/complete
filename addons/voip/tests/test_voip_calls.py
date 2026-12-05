# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestVoipCalls(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_us = cls.env.ref("base.us")
        cls.country_be = cls.env.ref("base.be")
        cls.alice = cls.env["res.partner"].create(
            {
                "name": "Alice Mercer",
                "phone": "+1 415 555 0101",
                "email": "alice.mercer@example.com",
                "country_id": cls.country_us.id,
            }
        )
        cls.demo_prov = cls.env.ref("voip.default_voip_provider", raise_if_not_found=False)
        if not cls.demo_prov:
            cls.demo_prov = cls.env["voip.provider"].create(
                {"name": "Test Demo Provider", "mode": "demo", "recording_policy": "user"}
            )
        cls.env.user.voip_provider_id = cls.demo_prov

    def _spawn_call(self, phone, direction="outgoing", **extra):
        payload = self.env["voip.call"].get_or_create(
            phone_number=phone, direction=direction, **extra
        )
        return self.env["voip.call"].browse(payload["id"]), payload

    def test_outgoing_call_lifecycle_and_duration(self):
        """A1: calling -> ongoing -> terminated computes duration and syncs presence."""
        rec, _ = self._spawn_call(
            "+1 415 555 0101",
            direction="outgoing",
            res_model="res.partner",
            res_id=self.alice.id,
        )
        self.assertEqual(
            (rec.state, rec.partner_id, rec.country_id), ("calling", self.alice, self.country_us)
        )
        self.assertTrue(rec.activity_id.automated and self.env.user.has_active_call)

        started = fields.Datetime.now() - timedelta(seconds=95)
        rec.start_call(start_date=started)
        self.assertEqual((rec.state, rec.start_date), ("ongoing", started))

        rec.end_call(end_date=started + timedelta(seconds=95))
        self.assertEqual(
            (rec.state, rec.duration, rec.duration_human_readable), ("terminated", 95, "1m 35s")
        )
        self.assertFalse(self.env.user.has_active_call)
        msg_body = str(rec.activity_mail_message_id.body)
        self.assertIn(f"/odoo/voip.call/{rec.id}", msg_body)
        self.assertIn("Call done (1m 35s)", msg_body)

    def test_aborted_outgoing_call_deletes_automated_activity(self):
        """A1: Aborting an unanswered outgoing call cleans up its automated activity."""
        rec, _ = self._spawn_call(
            "+1 415 555 0101", direction="outgoing", res_model="res.partner", res_id=self.alice.id
        )
        auto_act_id = rec.activity_id.id
        self.assertTrue(auto_act_id)

        rec.abort_call()
        self.assertEqual(rec.state, "aborted")
        self.assertFalse(rec.activity_id)
        self.assertFalse(self.env["mail.activity"].browse(auto_act_id).exists())

    def test_incoming_missed_call_counter_and_reset(self):
        """A2: Missed incoming calls increment unread badge until reset_last_seen_phone_call."""
        self.env.user.reset_last_seen_phone_call()
        self.assertEqual(self.env.user._get_missed_calls_count(), 0)

        rec, first_payload = self._spawn_call(
            "+32 2 555 0199", direction="incoming", control_handle="sip-handle-1001"
        )
        _, dup_payload = self._spawn_call(
            "+32 2 555 0199", direction="incoming", control_handle="sip-handle-1001"
        )
        self.assertEqual(first_payload["id"], dup_payload["id"])
        self.assertEqual(rec.country_id, self.country_be)

        rec.miss_call()
        self.assertEqual(rec.state, "missed")
        self.assertGreaterEqual(self.env.user._get_missed_calls_count(), 1)

        self.env.user.reset_last_seen_phone_call()
        self.assertEqual(self.env.user._get_missed_calls_count(), 0)

    def test_invalid_transition_and_race_recovery(self):
        """A1: Invalid transitions raise UserError; end-before-start recovers duration."""
        rec, _ = self._spawn_call("+1 415 555 0101", direction="outgoing")

        with self.assertRaises(UserError):
            rec.miss_call()

        ended_at = fields.Datetime.now()
        started_at = ended_at - timedelta(seconds=42)
        rec.end_call(end_date=ended_at)
        self.assertEqual((rec.state, rec.duration), ("terminated", 0))

        rec.start_call(start_date=started_at)
        self.assertEqual((rec.state, rec.duration), ("terminated", 42))

    def test_stuck_call_cleanup_cron(self):
        """A2/R11: Monthly cron transitions stuck calling (>5m) & ongoing (>4h) calls."""
        call_env = self.env["voip.call"]
        stale_ring = call_env.create(
            {
                "phone_number": "+1 415 555 0190",
                "direction": "outgoing",
                "state": "calling",
                "user_id": self.env.uid,
            }
        )
        stale_talk = call_env.create(
            {
                "phone_number": "+1 415 555 0191",
                "direction": "incoming",
                "state": "ongoing",
                "start_date": fields.Datetime.now() - timedelta(hours=5),
                "user_id": self.env.uid,
            }
        )
        ten_min_ago = fields.Datetime.now() - timedelta(minutes=10)
        self.env.cr.execute(
            "UPDATE voip_call SET create_date = %s WHERE id = %s", [ten_min_ago, stale_ring.id]
        )
        self.env.invalidate_all()

        self.assertGreaterEqual(call_env._cleanup_stuck_calls(), 2)
        self.assertEqual(
            (stale_ring.state, stale_talk.state), ("ended_unexpectedly", "ended_unexpectedly")
        )

    def test_log_call_wizard_attaches_activity_to_contact(self):
        """A4: action_log_call wizard creates and completes a phonecall activity."""
        finished = self.env["voip.call"].create(
            {
                "phone_number": "+1 415 555 0101",
                "direction": "outgoing",
                "state": "terminated",
                "duration": 65,
                "start_date": fields.Datetime.now() - timedelta(seconds=65),
                "partner_id": self.alice.id,
                "user_id": self.env.uid,
            }
        )
        act_dict = finished.action_log_call()
        self.assertEqual(act_dict["res_model"], "mail.activity.schedule")
        self.assertTrue(act_dict["views"])

        # Exercise Form + onchange with action_log_call() context (F1 dynamic domains)
        view = self.env.ref("voip.voip_activity_schedule_form_view")
        with Form(
            self.env["mail.activity.schedule"].with_context(act_dict["context"]), view=view
        ) as form:
            self.assertEqual(form.contact_id, self.alice)
            self.assertEqual(form.activity_type_id.category, "phonecall")
            form.summary = "Confirmed order details"
            wizard = form.save()

        wizard.action_log_voip_call()
        self.assertEqual(
            (finished.activity_res_model, finished.activity_res_id), ("res.partner", self.alice.id)
        )
        self.assertIn("Confirmed order details", str(finished.activity_mail_message_id.body))
