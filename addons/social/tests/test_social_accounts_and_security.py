# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64
from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSocialAccountsAndSecurity(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Social Branch Company"})

        cls.media_community = cls.env.ref("social.social_media_sandbox_community")
        cls.media_microblog = cls.env.ref("social.social_media_sandbox_microblog")
        cls.stream_type_comm = cls.env.ref("social.stream_type_sandbox_community_posts")

        cls.user_1 = cls.env["res.users"].create(
            {
                "name": "Social User One",
                "login": "social_user_one_test",
                "email": "social_user_one@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [(6, 0, [cls.env.ref("social.group_social_user").id])],
            }
        )
        cls.user_2 = cls.env["res.users"].create(
            {
                "name": "Social User Two",
                "login": "social_user_two_test",
                "email": "social_user_two@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id])],
                "group_ids": [(6, 0, [cls.env.ref("social.group_social_user").id])],
            }
        )
        cls.manager = cls.env["res.users"].create(
            {
                "name": "Social Manager Test",
                "login": "social_manager_test",
                "email": "social_manager@example.com",
                "company_id": cls.company_a.id,
                "company_ids": [(6, 0, [cls.company_a.id, cls.company_b.id])],
                "group_ids": [(6, 0, [cls.env.ref("social.group_social_manager").id])],
            }
        )

        # Archive pre-existing demo accounts so counts are exact
        cls.env["social.account"].search([]).write({"active": False})

    def test_a3_auto_selection_split_image_isolation_and_company_rules(self):
        Account = self.env["social.account"]

        # 1. With 1 network & <= 3 accounts: auto-selects accounts and defaults to split mode
        acc1 = Account.create(
            {
                "name": "Alpha Page",
                "media_id": self.media_community.id,
                "company_id": self.company_a.id,
            }
        )
        self.assertEqual(acc1.display_name, "[Community Page] Alpha Page")

        post_single = self.env["social.post"].create({"message": "Single network post"})
        self.assertEqual(post_single.account_ids, acc1)
        self.assertTrue(post_single.is_split_per_media)

        # 2. Add 3 more accounts (total 4 > 3 across 2 networks) -> leaves selection empty & unified
        acc2 = Account.create(
            {
                "name": "Beta Page",
                "media_id": self.media_community.id,
                "company_id": self.company_a.id,
            }
        )
        acc3 = Account.create(
            {
                "name": "Gamma Micro",
                "media_id": self.media_microblog.id,
                "company_id": self.company_a.id,
            }
        )
        acc4 = Account.create(
            {
                "name": "Delta Micro",
                "media_id": self.media_microblog.id,
                "company_id": self.company_a.id,
            }
        )
        post_many = self.env["social.post"].create({"message": "Many accounts post"})
        self.assertFalse(post_many.account_ids)
        self.assertFalse(post_many.is_split_per_media)

        # 3. Split-per-network image duplication isolates image records across tabs
        att = self.env["ir.attachment"].create(
            {
                "name": "sample.png",
                "raw": base64.b64decode(
                    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
                ),
                "mimetype": "image/png",
                "res_model": "social.post.image",
            }
        )
        img = self.env["social.post.image"].create({"attachment_id": att.id, "sequence": 10})
        split_post = self.env["social.post"].create(
            {
                "message": "Split image isolation check",
                "account_ids": [(6, 0, [acc1.id, acc3.id])],
                "image_ids": [(6, 0, [img.id])],
            }
        )
        split_post.action_split_per_media()
        self.assertTrue(split_post.is_split_per_media)
        self.assertEqual(len(split_post.sandbox_community_image_ids), 1)
        self.assertEqual(len(split_post.sandbox_microblog_image_ids), 1)
        self.assertNotEqual(
            split_post.sandbox_community_image_ids.id,
            split_post.sandbox_microblog_image_ids.id,
        )
        # Deleting an image on Community tab leaves Microblog tab untouched
        split_post.write({"sandbox_community_image_ids": [(5, 0, 0)]})
        self.assertEqual(len(split_post.sandbox_community_image_ids), 0)
        self.assertEqual(len(split_post.sandbox_microblog_image_ids), 1)

        # 4. Multi-company constraint blocks cross-company account assignment (R2)
        acc_b = Account.create(
            {
                "name": "Company B Account",
                "media_id": self.media_community.id,
                "company_id": self.company_b.id,
            }
        )
        with self.assertRaises(ValidationError):
            self.env["social.post"].create(
                {
                    "message": "Cross-company violation",
                    "company_id": self.company_a.id,
                    "account_ids": [(6, 0, [acc_b.id])],
                }
            )

        # 5. Trend formula (R10) & Relative published date formatting (R11)
        self.assertEqual(Account._compute_trend(100, 100), 0.0)
        self.assertAlmostEqual(Account._compute_trend(120, 20), 20.0, places=2)
        recent_dt = fields.Datetime.now() - timedelta(hours=3)
        self.assertIn("3 hours", self.env["social.stream.post"]._format_published_date(recent_dt))
        self.assertTrue(acc2 and acc4)

    def test_a3_role_permissions_own_delete_and_webhook_restriction(self):
        acc = self.env["social.account"].create(
            {
                "name": "Permissions Page",
                "media_id": self.media_community.id,
                "company_id": self.company_a.id,
            }
        )

        # Social User cannot create/modify/delete Social Accounts or register webhooks
        with self.assertRaises(AccessError):
            self.env["social.account"].with_user(self.user_1).create(
                {"name": "Unauthorized", "media_id": self.media_community.id}
            )
        with self.assertRaises(AccessError):
            acc.with_user(self.user_1).action_register_webhook()

        # Social Manager can register & delete webhooks
        acc.with_user(self.manager).action_register_webhook()
        self.assertTrue(acc.is_livechat_webhook_registered)
        acc.with_user(self.manager).action_delete_webhook()
        self.assertFalse(acc.is_livechat_webhook_registered)

        # Social User 1 creates post & stream; User 2 can read/edit post but cannot delete it
        post_u1 = (
            self.env["social.post"]
            .with_user(self.user_1)
            .create(
                {
                    "message": "User 1 original post",
                    "company_id": self.company_a.id,
                    "account_ids": [(6, 0, [acc.id])],
                }
            )
        )
        post_u1.with_user(self.user_2).write({"message": "Edited by User 2"})
        with self.assertRaises(AccessError):
            post_u1.with_user(self.user_2).unlink()

        stream_u1 = (
            self.env["social.stream"]
            .with_user(self.user_1)
            .with_context(social_skip_initial_fetch=True)
            .create(
                {
                    "media_id": self.media_community.id,
                    "account_id": acc.id,
                    "stream_type_id": self.stream_type_comm.id,
                }
            )
        )
        with self.assertRaises(AccessError):
            stream_u1.with_user(self.user_2).unlink()

        # Owner (user_1) CAN delete their own post and stream
        post_u1.with_user(self.user_1).unlink()
        stream_u1.with_user(self.user_1).unlink()
