# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSocialPosts(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.social_user = cls.env["res.users"].create(
            {
                "name": "Social Editor",
                "login": "social_editor_posts_test",
                "email": "social_editor_posts@example.com",
                "group_ids": [(6, 0, [cls.env.ref("social.group_social_user").id])],
            }
        )
        cls.media_community = cls.env.ref("social.social_media_sandbox_community")
        cls.media_microblog = cls.env.ref("social.social_media_sandbox_microblog")

        # Keep existing demo accounts archived inside this test savepoint so auto-selection is clean
        cls.env["social.account"].search([]).write({"active": False})

        cls.acc_community = cls.env["social.account"].create(
            {
                "name": "Studio Community",
                "social_account_handle": "@studiocomm",
                "media_id": cls.media_community.id,
                "company_id": cls.company.id,
            }
        )
        cls.acc_microblog = cls.env["social.account"].create(
            {
                "name": "Studio Microblog",
                "social_account_handle": "@studiomicro",
                "media_id": cls.media_microblog.id,
                "company_id": cls.company.id,
            }
        )
        cls.campaign = cls.env["utm.campaign"].create(
            {
                "name": "Spring Launch Test",
                "title": "Spring Launch Test",
            }
        )

    def test_a1_post_lifecycle_validation_utm_shortening_and_clicks(self):
        Post = self.env["social.post"].with_user(self.social_user)

        # 1. Unified draft with neither message nor images raises ValidationError (R3)
        with self.assertRaises(ValidationError):
            Post.create(
                {
                    "message": "   ",
                    "account_ids": [(6, 0, [self.acc_community.id])],
                }
            )

        # 2. Message exceeding Microblog 280-char limit blocks posting (R4)
        over_limit_post = Post.create(
            {
                "message": "A" * 290,
                "account_ids": [(6, 0, [self.acc_microblog.id])],
            }
        )
        with self.assertRaises(ValidationError):
            over_limit_post.action_post_now()

        # 3. Publishing with no selected accounts raises UserError
        no_account_post = Post.create(
            {
                "message": "Valid message without accounts",
                "account_ids": [(6, 0, [])],
            }
        )
        with self.assertRaises(UserError):
            no_account_post.action_post_now()

        # 4. Valid post with URL -> Post Now creates Live Posts, shortens UTM URLs, logs Chatter
        post = Post.create(
            {
                "message": "Read our launch notes at https://example.org/launch #spring",
                "utm_campaign_id": self.campaign.id,
                "account_ids": [(6, 0, [self.acc_community.id, self.acc_microblog.id])],
            }
        )
        self.assertTrue(post.display_name.endswith("(Draft)"))
        self.assertTrue(post.is_hatched)

        post.action_post_now()
        self.assertEqual(post.state, "posted")
        self.assertFalse(post.is_hatched)
        self.assertEqual(len(post.live_post_ids), 2)
        self.assertTrue(all(lp.state == "posted" for lp in post.live_post_ids))
        for lp in post.live_post_ids:
            self.assertIn("/r/", lp.message)
            self.assertNotIn("https://example.org/launch", lp.message)

        chatter_bodies = " ".join(post.message_ids.mapped("body"))
        self.assertIn("Message posted", chatter_bodies)

        # 5. Recording link.tracker clicks updates post.click_count & Digest KPI
        trackers = (
            self.env["link.tracker"]
            .sudo()
            .search([("utm_reference", "=", f"social.post,{post.id}")])
        )
        self.assertTrue(trackers)
        self.env["link.tracker.click"].sudo().create(
            [
                {"link_id": trackers[0].id, "campaign_id": self.campaign.id, "ip": "203.0.113.1"},
                {"link_id": trackers[0].id, "campaign_id": self.campaign.id, "ip": "203.0.113.2"},
            ]
        )
        post.invalidate_recordset(["click_count"])
        self.assertEqual(post.click_count, 2)

        digest = self.env.ref("digest.digest_digest_default")
        self.assertTrue(digest.kpi_nbr_of_clicks)
        now = fields.Datetime.now()
        digest_ctx = digest.with_context(
            start_datetime=now - timedelta(days=1),
            end_datetime=now + timedelta(days=1),
        )
        self.assertGreaterEqual(digest_ctx.kpi_nbr_of_clicks_value, 2)

    def test_a2_scheduling_past_guard_cron_and_partial_failure_retry(self):
        Post = self.env["social.post"].with_user(self.social_user)

        # 1. Past-date scheduling raises UserError (R5)
        past_post = Post.create(
            {
                "message": "Attempt past schedule",
                "scheduled_date": fields.Datetime.now() - timedelta(hours=2),
                "account_ids": [(6, 0, [self.acc_community.id])],
            }
        )
        with self.assertRaises(UserError):
            past_post.action_add_to_queue()

        # 2. Future schedule -> Reset to Draft -> Reschedule -> Cron publish
        future_dt = fields.Datetime.now() + timedelta(hours=4)
        sched_post = Post.create(
            {
                "message": "Scheduled announcement #upcoming",
                "scheduled_date": future_dt,
                "account_ids": [(6, 0, [self.acc_community.id])],
            }
        )
        sched_post.action_add_to_queue()
        self.assertEqual(sched_post.state, "scheduled")
        self.assertEqual(sched_post.min_calendar_date, future_dt)

        sched_post.action_set_draft()
        self.assertEqual(sched_post.state, "draft")

        # Move schedule to due now and run cron
        sched_post.write({"scheduled_date": fields.Datetime.now() + timedelta(seconds=2)})
        sched_post.action_add_to_queue()
        sched_post.sudo().write({"scheduled_date": fields.Datetime.now() - timedelta(minutes=1)})
        self.env["social.post"]._cron_publish_scheduled()
        self.assertEqual(sched_post.state, "posted")
        self.assertEqual(len(sched_post.live_post_ids), 1)
        self.assertEqual(sched_post.live_post_ids.state, "posted")

        # 3. Partial failure -> has_post_errors + Chatter summary + Retry succeeds
        self.acc_microblog.sudo().write({"sandbox_should_fail": True})
        partial_post = Post.create(
            {
                "message": "Multi-channel release with simulated error",
                "account_ids": [(6, 0, [self.acc_community.id, self.acc_microblog.id])],
            }
        )
        partial_post.action_post_now()
        self.assertEqual(partial_post.state, "posted")
        self.assertTrue(partial_post.has_post_errors)

        failed_lp = partial_post.live_post_ids.filtered(lambda lp: lp.state == "failed")
        self.assertEqual(len(failed_lp), 1)
        self.assertTrue(failed_lp.failure_reason)
        chatter_text = " ".join(partial_post.message_ids.mapped("body"))
        self.assertIn("partially posted", chatter_text.lower())

        # Clear failure condition and Retry
        self.acc_microblog.sudo().write({"sandbox_should_fail": False})
        failed_lp.action_retry_post()
        self.assertEqual(failed_lp.state, "posted")
        self.assertFalse(partial_post.has_post_errors)

        # 4. Duplicate creates clean Draft copy
        dup_action = partial_post.action_duplicate()
        dup_post = self.env["social.post"].browse(dup_action["res_id"])
        self.assertEqual(dup_post.state, "draft")
        self.assertFalse(dup_post.scheduled_date)
        self.assertFalse(dup_post.published_date)
