# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEventSocialBridge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = cls.env["social.media"].search([], limit=1)
        if not cls.media:
            cls.media = cls.env["social.media"].create(
                {"name": "Community Sandbox", "media_type": "sandbox_community"}
            )
        cls.account = cls.env["social.account"].create(
            {
                "name": "Summit Feed",
                "media_id": cls.media.id,
            }
        )
        cls.template = cls.env["social.post.template"].create(
            {
                "message": "Countdown reminder for our upcoming conference.",
                "account_ids": [Command.set([cls.account.id])],
            }
        )
        cls.event_user = cls.env["res.users"].create(
            {
                "name": "Event Coordinator",
                "login": "event_coord_social_test",
                "email": "coord@example.test",
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("base.group_user").id,
                            cls.env.ref("event.group_event_user").id,
                        ]
                    )
                ],
            }
        )
        start_at = fields.Datetime.now() + timedelta(days=5)
        cls.event = cls.env["event.event"].create(
            {
                "name": "Autumn Summit",
                "date_begin": start_at,
                "date_end": start_at + timedelta(days=2),
            }
        )
        cls.event_type = cls.env["event.type"].create({"name": "Conference Series"})

    def test_event_user_schedule_guard_dispatch_and_cascade(self):
        env_user = self.env(user=self.event_user)
        readable = env_user["social.post.template"].browse(self.template.id)
        self.assertIn("Countdown", readable.display_message)
        self.assertEqual(env_user["social.account"].browse(self.account.id).name, "Summit Feed")

        ref_str = f"social.post.template,{self.template.id}"
        with self.assertRaises(UserError):
            env_user["event.mail"].create(
                {
                    "event_id": self.event.id,
                    "interval_nbr": 0,
                    "interval_unit": "now",
                    "interval_type": "after_sub",
                    "template_ref": ref_str,
                }
            )
        with self.assertRaises(UserError):
            self.env["event.type.mail"].create(
                {
                    "event_type_id": self.event_type.id,
                    "interval_nbr": 0,
                    "interval_unit": "now",
                    "interval_type": "after_sub",
                    "template_ref": ref_str,
                }
            )

        scheduler = env_user["event.mail"].create(
            {
                "event_id": self.event.id,
                "interval_nbr": 2,
                "interval_unit": "days",
                "interval_type": "before_event",
                "template_ref": ref_str,
            }
        )
        type_row = self.env["event.type.mail"].create(
            {
                "event_type_id": self.event_type.id,
                "interval_nbr": 1,
                "interval_unit": "days",
                "interval_type": "before_event",
                "template_ref": ref_str,
            }
        )
        self.assertEqual(scheduler.notification_type, "social_post")
        self.assertEqual(type_row.notification_type, "social_post")

        # Empty account list -> skipped with logged warning
        self.template.write({"account_ids": [Command.clear()]})
        with self.assertLogs("odoo.addons.event_social.models.event_mail", level="WARNING"):
            kept = scheduler._filter_template_ref()
        self.assertFalse(kept)

        # Linked account -> publishes under elevated rights and records count
        self.template.write({"account_ids": [Command.set([self.account.id])]})
        self.assertEqual(scheduler._filter_template_ref(), scheduler)
        before_count = self.env["social.post"].search_count([])
        scheduler._execute_event_based()
        self.assertEqual(self.env["social.post"].search_count([]), before_count + 1)
        self.assertTrue(scheduler.mail_done)
        self.assertEqual(scheduler.mail_count_done, 1)

        # Deleting template removes referencing event and event-type rows
        sched_id, type_row_id = scheduler.id, type_row.id
        self.template.unlink()
        self.assertFalse(self.env["event.mail"].browse(sched_id).exists())
        self.assertFalse(self.env["event.type.mail"].browse(type_row_id).exists())
