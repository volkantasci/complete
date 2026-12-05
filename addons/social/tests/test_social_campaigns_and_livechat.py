# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import base64

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestSocialCampaignsAndLivechat(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media_community = cls.env.ref("social.social_media_sandbox_community")
        cls.stream_type_comm = cls.env.ref("social.stream_type_sandbox_community_posts")
        cls.account = cls.env["social.account"].create(
            {
                "name": "Nordic Livechat Page",
                "social_account_handle": "@nordiclivechat",
                "media_id": cls.media_community.id,
                "company_id": cls.env.company.id,
            }
        )

    def test_a4_campaign_aggregation_and_new_post_action(self):
        campaign = self.env["utm.campaign"].create(
            {
                "name": "Winter Craft Fair",
                "title": "Winter Craft Fair",
            }
        )
        post1 = self.env["social.post"].create(
            {
                "message": "First campaign announcement",
                "utm_campaign_id": campaign.id,
                "account_ids": [(6, 0, [self.account.id])],
            }
        )
        post2 = self.env["social.post"].create(
            {
                "message": "Second campaign announcement",
                "utm_campaign_id": campaign.id,
                "account_ids": [(6, 0, [self.account.id])],
            }
        )
        self.env["social.live.post"].create(
            [
                {
                    "post_id": post1.id,
                    "account_id": self.account.id,
                    "state": "posted",
                    "likes_count": 30,
                    "comments_count": 5,
                    "shares_count": 10,
                },
                {
                    "post_id": post2.id,
                    "account_id": self.account.id,
                    "state": "posted",
                    "likes_count": 20,
                    "comments_count": 4,
                    "shares_count": 6,
                },
            ]
        )

        self.assertEqual(campaign.social_posts_count, 2)
        self.assertEqual(campaign.social_engagement, 75)

        action = campaign.action_create_new_post()
        self.assertEqual(action["res_model"], "social.post")
        self.assertEqual(action["context"]["default_utm_campaign_id"], campaign.id)

    def test_a4_livechat_inbound_routing_dedup_away_message_and_hmac_download(self):
        livechat_channel = self.env["im_livechat.channel"].create(
            {
                "name": "Social Care Desk",
                "user_ids": [(5, 0, 0)],
                "social_away_message": "We are currently away and will reply soon.",
            }
        )
        self.account.write({"livechat_channel_id": livechat_channel.id})

        # 1. Inbound message when no operator is online -> no_agent + away message + channel naming
        discuss_ch = livechat_channel._social_livechat_on_media_message(
            social_account=self.account,
            message_id="ext-msg-101",
            guest_name="Soren Lind",
            body="Hello, do you ship oak desks internationally?",
        )
        self.assertTrue(discuss_ch)
        self.assertEqual(discuss_ch.name, "Soren Lind (Nordic Livechat Page)")
        self.assertEqual(discuss_ch.livechat_social_account_id, self.account)
        self.assertEqual(discuss_ch.livechat_failure, "no_agent")
        self.assertIn(discuss_ch, livechat_channel.social_discuss_channel_need_action_ids)
        self.assertEqual(livechat_channel.social_discuss_channel_need_action_count, 1)

        bodies = " ".join(discuss_ch.message_ids.mapped("body"))
        self.assertIn("ship oak desks", bodies)
        self.assertIn("currently away", bodies)

        # 2. Replaying same message_id is deduplicated cleanly
        msg_count_before = len(discuss_ch.message_ids)
        replayed = livechat_channel._social_livechat_on_media_message(
            social_account=self.account,
            message_id="ext-msg-101",
            guest_name="Soren Lind",
            body="Hello, do you ship oak desks internationally?",
        )
        self.assertEqual(replayed, discuss_ch)
        self.assertEqual(len(discuss_ch.message_ids), msg_count_before)

        # 3. Public signed attachment download validates HMAC token and rejects missing/tampered
        raw_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        att = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": "pixel.png",
                    "raw": raw_png,
                    "mimetype": "image/png",
                }
            )
        )
        token = self.env["social.account"]._get_attachment_token(att)

        resp_missing = self.url_open(f"/social/download_attachment/{att.id}/pixel.png")
        self.assertEqual(resp_missing.status_code, 403)

        resp_bad = self.url_open(f"/social/download_attachment/{att.id}/pixel.png?token=tampered")
        self.assertEqual(resp_bad.status_code, 403)

        resp_ok = self.url_open(f"/social/download_attachment/{att.id}/pixel.png?token={token}")
        self.assertEqual(resp_ok.status_code, 200)
        self.assertEqual(resp_ok.content, raw_png)

        # 4. Stream post comments/likes model API works cleanly
        stream = (
            self.env["social.stream"]
            .with_context(social_skip_initial_fetch=True)
            .create(
                {
                    "media_id": self.media_community.id,
                    "account_id": self.account.id,
                    "stream_type_id": self.stream_type_comm.id,
                }
            )
        )
        sp = self.env["social.stream.post"].create(
            {
                "stream_id": stream.id,
                "author_name": self.account.name,
                "message": "Testing interactive comments!",
                "likes_count": 5,
            }
        )
        like_res = sp.action_toggle_like()
        self.assertTrue(like_res["user_likes"])
        self.assertEqual(like_res["likes_count"], 6)

        add_res = sp.add_comment("First comment")
        cid = add_res["comment"]["id"]
        self.assertEqual(sp.comments_count, 1)
        sp.add_comment("Nested reply", parent_comment_id=cid)
        self.assertEqual(sp.comments_count, 2)
        sp.edit_comment(cid, "Updated first comment")
        data = sp.get_comments_data()
        self.assertEqual(data["comments"][0]["message"], "Updated first comment")
        self.assertEqual(len(data["comments"][0]["replies"]), 1)
        sp.delete_comment(cid)
        self.assertEqual(sp.comments_count, 0)
