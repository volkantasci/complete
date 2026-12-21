# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json
import uuid
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.mail.tools.web_push import DeviceUnreachableError
from odoo.addons.social_push_notifications.models import social_live_post
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

PUBLIC_KEY = "social_push_notifications.vapid_public_key"
PRIVATE_KEY = "social_push_notifications.vapid_private_key"


@tagged("post_install", "-at_install")
class TestSocialPushNotifications(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].search([], limit=1)
        if not cls.website:
            cls.website = cls.env["website"].create({"name": "Push Test Website"})
        cls.website.write(
            {
                "enable_push_notifications": True,
                "notification_request_title": "Keep me posted",
                "notification_request_body": "Get browser updates from our website.",
                "notification_request_delay": 2,
            }
        )
        cls.media = cls.env.ref(
            "social_push_notifications.social_media_push_notifications"
        )
        cls.account = cls.website._create_push_accounts()[:1]
        cls.social_user = cls.env["res.users"].create(
            {
                "name": "Push Social User",
                "login": "push_social_user_test",
                "email": "push_social_user_test@example.com",
                "group_ids": [(6, 0, [cls.env.ref("social.group_social_user").id])],
            }
        )

    def _create_visitor(self, with_subscription=True, endpoint=None, last_connection=None):
        vals = {
            "access_token": uuid.uuid4().hex,
            "website_id": self.website.id,
        }
        if last_connection:
            vals["last_connection_datetime"] = last_connection
        visitor = self.env["website.visitor"].sudo().create(vals)
        if with_subscription:
            self.env["website.visitor.push.subscription"].sudo().create(
                {
                    "endpoint": endpoint
                    or f"https://push.example.test/{uuid.uuid4().hex}",
                    "keys": json.dumps({"p256dh": "test-p256dh", "auth": "test-auth"}),
                    "website_visitor_id": visitor.id,
                }
            )
            visitor.invalidate_recordset(["has_push_notifications"])
        return visitor

    def _create_push_post(self, **values):
        vals = {
            "account_ids": [(6, 0, [self.account.id])],
            "is_split_per_media": False,
            "push_notification_title": "New release",
            "push_notification_message": "The new release is live on the site.",
            "push_notification_target_url": "https://example.com/release",
        }
        vals.update(values)
        return self.env["social.post"].sudo().create(vals)

    def test_vapid_keys_and_stale_subscription_rotation(self):
        params = self.env["ir.config_parameter"].sudo()
        private_key, public_key = params._get_vapid_keys()
        self.assertTrue(private_key)
        self.assertTrue(public_key)
        self.assertEqual(params.get_str(PUBLIC_KEY), public_key)
        self.assertEqual(params.get_str(PRIVATE_KEY), private_key)
        visitor = self._create_visitor()
        self.assertTrue(visitor.has_push_notifications)
        rotated_private, rotated_public = params._get_vapid_keys(regenerate=True)
        self.assertNotEqual(private_key, rotated_private)
        self.assertNotEqual(public_key, rotated_public)
        self.assertFalse(
            self.env["website.visitor.push.subscription"].sudo().search([])
        )

    def test_visitor_cleanup_excludes_subscribed_and_merge_preserves(self):
        params = self.env["ir.config_parameter"].sudo()
        params.set_int("website.visitor.live.days", 30)
        old_date = fields.Datetime.now() - timedelta(days=90)
        inactive = self._create_visitor(
            with_subscription=False, last_connection=old_date
        )
        subscribed = self._create_visitor(
            with_subscription=True, last_connection=old_date
        )
        inactive_ids = (
            self.env["website.visitor"].sudo().search(
                self.env["website.visitor"]._inactive_visitors_domain()
            ).ids
        )
        self.assertIn(inactive.id, inactive_ids)
        self.assertNotIn(subscribed.id, inactive_ids)

        partner = self.env["res.partner"].create(
            {"name": "Push Merge Partner", "email": "push_merge@example.com"}
        )
        target = (
            self.env["website.visitor"]
            .sudo()
            .create({"access_token": str(partner.id), "website_id": self.website.id})
        )
        anonymous = self._create_visitor(with_subscription=True)
        subscription = anonymous.push_subscription_ids
        anonymous._merge_visitor(target)
        self.assertFalse(anonymous.exists())
        self.assertEqual(subscription.website_visitor_id, target)
        target.invalidate_recordset(["has_push_notifications"])
        self.assertTrue(target.has_push_notifications)

    def test_account_statistics_and_push_account_provisioning(self):
        self._create_visitor(with_subscription=True)
        self.account._compute_statistics()
        self.assertGreaterEqual(self.account.audience, 1)
        count_before = (
            self.env["social.account"]
            .sudo()
            .search_count(
                [("media_id", "=", self.media.id), ("website_id", "=", self.website.id)]
            )
        )
        self.assertEqual(count_before, 1)
        self.website._create_push_accounts()
        count_after = (
            self.env["social.account"]
            .sudo()
            .search_count(
                [("media_id", "=", self.media.id), ("website_id", "=", self.website.id)]
            )
        )
        self.assertEqual(count_after, 1)

    def test_website_push_settings_configuration(self):
        self.website.write(
            {
                "notification_request_title": "Custom title",
                "notification_request_body": "Custom body",
                "notification_request_delay": 5,
            }
        )
        config = self.website._get_push_notification_config()
        self.assertTrue(config["enabled"])
        self.assertEqual(config["title"], "Custom title")
        self.assertEqual(config["body"], "Custom body")
        self.assertEqual(config["delay"], 5)
        settings = self.env["res.config.settings"].create(
            {"website_id": self.website.id}
        )
        self.assertEqual(settings.notification_request_title, "Custom title")
        self.assertEqual(settings.notification_request_delay, 5)

    def test_push_post_validation_preview_and_dispatch(self):
        with self.assertRaises(ValidationError):
            self._create_push_post(push_notification_message="   ")
        self.env["ir.config_parameter"].sudo()._get_vapid_keys()
        visitors = [
            self._create_visitor(endpoint="https://push.example.test/live-1"),
            self._create_visitor(endpoint="https://push.example.test/live-2"),
            self._create_visitor(endpoint="https://push.example.test/live-3-gone"),
        ]
        post = self._create_push_post()
        self.assertEqual(post.visitor_domain, "[['has_push_notifications', '!=', False]]")
        self.assertEqual(post.push_notifications_visitor_count, len(visitors))
        preview = str(post.push_notifications_preview)
        self.assertIn("New release", preview)
        self.assertIn("The new release is live", preview)
        self.env["ir.config_parameter"].sudo().set_int(
            "social_push_notifications.batch_size", 1
        )
        calls = []

        def fake_push(**kwargs):
            calls.append(kwargs)
            if "gone" in kwargs["device"]["endpoint"]:
                raise DeviceUnreachableError("Device Unreachable")
            return None

        with patch.object(
            social_live_post, "push_to_end_point", side_effect=fake_push
        ):
            post.action_post_now()
            live_post = post.live_post_ids
            self.assertEqual(live_post.media_type, "push_notifications")
            self.assertEqual(live_post.state, "ready")
            self.env["social.post"]._cron_publish_scheduled()
        self.assertEqual(len(calls), 3)
        self.assertEqual(live_post.state, "posted")
        self.assertEqual(post.state, "posted")
        self.assertGreater(live_post.last_push_subscription_id, 0)
        subscriptions = self.env["website.visitor.push.subscription"].sudo().search(
            [("endpoint", "ilike", "push.example.test")]
        )
        self.assertEqual(len(subscriptions), 2)
        self.assertFalse(subscriptions.filtered(lambda s: "gone" in s.endpoint))

    def test_disabled_website_skips_delivery(self):
        self.website.enable_push_notifications = False
        self._create_visitor(endpoint="https://push.example.test/disabled-1")
        post = self._create_push_post()
        calls = []
        with patch.object(
            social_live_post,
            "push_to_end_point",
            side_effect=lambda **kwargs: calls.append(kwargs),
        ):
            post.action_post_now()
            self.env["social.post"]._cron_publish_scheduled()
        self.assertFalse(calls)
        self.assertEqual(post.live_post_ids.state, "posted")
        self.assertEqual(post.state, "posted")

    def test_utm_campaign_push_integration(self):
        campaign = self.env["utm.campaign"].create(
            {"name": "Push Campaign", "title": "Push Campaign"}
        )
        post = self._create_push_post(utm_campaign_id=campaign.id)
        campaign.invalidate_recordset()
        self.assertEqual(campaign.social_push_notifications_count, 1)
        self.assertEqual(campaign.social_push_notification_ids, post)
        action = campaign.action_redirect_to_push_notifications()
        self.assertEqual(action["res_model"], "social.post")
        self.assertTrue(
            any(
                isinstance(condition, tuple) and condition[2] == campaign.id
                for condition in action["domain"]
            )
        )
        new_action = campaign.action_send_push_notification()
        self.assertEqual(
            new_action["context"]["default_utm_campaign_id"], campaign.id
        )
        self.assertIn(
            "social_push_notifications.utm_source_push_notification",
            self.env["utm.mixin"].SELF_REQUIRED_UTM_REF,
        )
        source = self.env.ref(
            "social_push_notifications.utm_source_push_notification"
        )
        self.assertEqual(source._name, "utm.source")

    def test_visitor_push_actions_and_security(self):
        visitor = self._create_visitor(with_subscription=True)
        action = visitor.action_send_push_notification()
        self.assertEqual(action["res_model"], "social.post")
        self.assertEqual(
            action["context"]["default_account_ids"], [(6, 0, self.account.ids)]
        )
        bulk_action = visitor.action_send_push_notifications()
        self.assertIn(str(visitor.id), bulk_action["context"]["default_visitor_domain"])
        track = (
            self.env["website.track"]
            .sudo()
            .create({"visitor_id": visitor.id, "url": "/push-test"})
        )
        records = [
            ("website.visitor", visitor),
            ("website.visitor.push.subscription", visitor.push_subscription_ids),
            ("website.track", track),
        ]
        for model_name, record in records:
            self.assertTrue(
                self.env[model_name]
                .with_user(self.social_user)
                .search([("id", "=", record.id)])
            )


@tagged("post_install", "-at_install")
class TestSocialPushNotificationsHttp(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].search([], limit=1)
        if not cls.website:
            cls.website = cls.env["website"].create({"name": "Push HTTP Website"})
        cls.website.write(
            {
                "enable_push_notifications": True,
                "notification_request_title": "Keep me posted",
                "notification_request_body": "Get browser updates from our website.",
                "notification_request_delay": 2,
            }
        )
        cls.website._create_push_accounts()

    def test_service_worker_and_config_routes(self):
        response = self.url_open("/social_push_notifications/service_worker.js")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Service-Worker-Allowed"), "/")
        content = response.text
        self.assertIn('addEventListener("push"', content)
        self.assertIn('addEventListener("notificationclick"', content)

        config_response = self.url_open(
            "/social_push_notifications/get_notification_request_config"
        )
        self.assertEqual(config_response.status_code, 200)
        config = config_response.json()
        self.assertTrue(config["enabled"])
        self.assertEqual(config["title"], "Keep me posted")
        self.assertEqual(config["delay"], 2)
        self.assertIn(
            "max-age=604800",
            config_response.headers.get("Cache-Control", ""),
        )

    def test_vapid_subscription_and_fetch_routes(self):
        public_key = self.make_jsonrpc_request(
            "/social_push_notifications/get_vapid_public_key", {}
        )
        self.assertTrue(public_key)
        self.assertEqual(
            public_key,
            self.env["ir.config_parameter"].sudo().get_str(PUBLIC_KEY),
        )
        endpoint = "https://push.example.test/http-save"
        result = self.make_jsonrpc_request(
            "/social_push_notifications/save_push_subscription",
            {
                "endpoint": endpoint,
                "keys": {"p256dh": "http-p256dh", "auth": "http-auth"},
                "vapid_public_key": public_key,
            },
        )
        self.assertTrue(result.get("success"))
        subscription = (
            self.env["website.visitor.push.subscription"]
            .sudo()
            .search([("endpoint", "=", endpoint)], limit=1)
        )
        self.assertTrue(subscription)
        config = self.make_jsonrpc_request(
            "/social_push_notifications/fetch_push_configuration", {}
        )
        self.assertEqual(config["vapid_public_key"], public_key)
        self.assertEqual(
            config["service_worker_url"],
            "/social_push_notifications/service_worker.js",
        )
        unregister = self.make_jsonrpc_request(
            "/social_push_notifications/unregister_push_subscription",
            {"endpoint": endpoint},
        )
        self.assertTrue(unregister)
        self.assertFalse(
            self.env["website.visitor.push.subscription"]
            .sudo()
            .search([("endpoint", "=", endpoint)])
        )

    def test_website_layout_injects_push_root(self):
        response = self.url_open("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("o_social_push_notifications_root", response.text)
        self.assertNotIn(
            "social_push_notifications.assets_push_notifications", response.text
        )
        login_response = self.url_open("/web/login")
        self.assertEqual(login_response.status_code, 200)
        self.assertNotIn(
            "social_push_notifications.assets_push_notifications", login_response.text
        )

    def test_frontend_assets_registered_in_web_frontend_bundle(self):
        assets_params = self.env["ir.asset"]._get_asset_params()
        frontend_paths = [
            entry[0]
            for entry in self.env["ir.asset"]._get_asset_paths(
                "web.assets_frontend", assets_params
            )
        ]
        for asset_path in (
            "/social_push_notifications/static/src/scss/push_frontend.scss",
            "/social_push_notifications/static/src/xml/push_notification_request.xml",
            "/social_push_notifications/static/src/js/push_notification_request.js",
            "/social_push_notifications/static/src/js/push_notification_request_interaction.js",
        ):
            self.assertIn(asset_path, frontend_paths)
        lazy_paths = [
            entry[0]
            for entry in self.env["ir.asset"]._get_asset_paths(
                "web.assets_frontend_lazy", assets_params
            )
        ]
        self.assertIn(
            "/social_push_notifications/static/src/js/push_notification_request_interaction.js",
            lazy_paths,
        )
