# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

from pathlib import Path

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSocialR27R28(TransactionCase):
    """R27 livechat tab waiting lookup, R28 mention suggestions selected accounts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media_community = cls.env.ref("social.social_media_sandbox_community")
        cls.account = cls.env["social.account"].create(
            {
                "name": "R28 Studio Page",
                "social_account_handle": "@r28studio",
                "media_id": cls.media_community.id,
            }
        )
        cls.other_account = cls.env["social.account"].create(
            {
                "name": "R28 Other Page",
                "social_account_handle": "@r28other",
                "media_id": cls.media_community.id,
            }
        )

    def test_r27_waiting_social_channel_lookup_split_from_or(self):
        from odoo.addons.social.controllers.social import (
            SocialLivechatMessagingMenuController,
        )

        livechat_user = self.env["res.users"].create(
            {
                "name": "R27 Livechat Agent",
                "login": "r27_livechat_agent",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("im_livechat.im_livechat_group_user").id,
                        ],
                    )
                ],
            }
        )
        other_user = self.env["res.users"].create(
            {
                "name": "R27 Other Agent",
                "login": "r27_other_agent",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            self.env.ref("base.group_user").id,
                            self.env.ref("im_livechat.im_livechat_group_user").id,
                        ],
                    )
                ],
            }
        )
        im_channel = self.env["im_livechat.channel"].create(
            {
                "name": "R27 Care Desk",
                "user_ids": [(6, 0, [livechat_user.id])],
            }
        )
        self.account.write({"livechat_channel_id": im_channel.id})

        def _waiting_channel(user, failure="no_agent", end_dt=False):
            return self.env["discuss.channel"].create(
                {
                    "name": f"R27 {user.login} {failure}",
                    "channel_type": "livechat",
                    "livechat_social_account_id": self.account.id,
                    "livechat_failure": failure,
                    "livechat_end_dt": end_dt,
                    "livechat_channel_id": im_channel.id,
                }
            )

        waiting = _waiting_channel(livechat_user)
        ended = _waiting_channel(livechat_user, end_dt="2026-12-01 10:00:00")
        not_waiting = _waiting_channel(livechat_user, failure="no_answer")
        # Non-social livechat channel must not be picked up
        non_social = self.env["discuss.channel"].create(
            {
                "name": "R27 Non Social",
                "channel_type": "livechat",
                "livechat_failure": "no_agent",
                "livechat_channel_id": im_channel.id,
            }
        )

        env_user = self.env(user=livechat_user)
        ids = SocialLivechatMessagingMenuController._social_waiting_channel_ids(env_user)
        self.assertIn(waiting.id, ids)
        self.assertNotIn(ended.id, ids)
        self.assertNotIn(not_waiting.id, ids)
        self.assertNotIn(non_social.id, ids)
        # Another user's channel set is empty
        self.assertEqual(
            SocialLivechatMessagingMenuController._social_waiting_channel_ids(
                self.env(user=other_user)
            ),
            [],
        )
        # The tab domain adds the waiting channels as a simple identifier membership
        # (IN list) and adds no condition for an empty waiting set.
        source = (
            Path(__file__).resolve().parents[1] / "controllers/social.py"
        ).read_text(encoding="utf-8")
        self.assertIn('domain |= Domain("id", "in", waiting_ids)', source)
        self.assertIn("if waiting_ids:", source)
        self.assertNotIn('("livechat_channel_id.user_ids", "in", [request.env.user.id])', source)

    def test_r28_mention_suggestions_honour_selected_accounts(self):
        results = self.env["social.account"].search_mention_suggestions("studio")
        names = [item["name"] for item in results]
        self.assertIn("R28 Studio Page", names)
        # Context restriction limits results to the selected accounts
        results = (
            self.env["social.account"]
            .with_context(selected_social_account_ids=[self.account.id])
            .search_mention_suggestions("page")
        )
        names = [item["name"] for item in results]
        self.assertIn("R28 Studio Page", names)
        self.assertNotIn("R28 Other Page", names)
        # Selected account with a non-matching term returns nothing
        results = (
            self.env["social.account"]
            .with_context(selected_social_account_ids=[self.account.id])
            .search_mention_suggestions("other")
        )
        self.assertNotIn("R28 Other Page", [item["name"] for item in results])
        # The composer passes the selected account ids in the call context
        js_path = (
            Path(__file__).resolve().parents[1]
            / "static/src/js/fields/social_fields.js"
        )
        source = js_path.read_text(encoding="utf-8")
        self.assertIn("selected_social_account_ids", source)
        self.assertIn("currentIds", source)
