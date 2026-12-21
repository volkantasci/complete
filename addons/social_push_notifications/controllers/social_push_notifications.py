# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import json

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools.misc import file_open


class PushNotificationsController(http.Controller):
    @classmethod
    def _get_site(cls):
        website = getattr(request.env, "website", None)
        if website:
            return website
        return request.env["website"].sudo().search([], limit=1)

    @classmethod
    def _get_subscription_json(cls, keys):
        if isinstance(keys, str):
            try:
                keys = json.loads(keys)
            except (TypeError, ValueError) as exc:
                raise UserError(_("The browser subscription keys are invalid.")) from exc
        if not isinstance(keys, dict):
            raise UserError(_("The browser subscription keys are invalid."))
        p256dh = keys.get("p256dh")
        auth = keys.get("auth")
        if not isinstance(p256dh, str) or not p256dh or not isinstance(auth, str) or not auth:
            raise UserError(_("The browser subscription keys are incomplete."))
        return json.dumps({"p256dh": p256dh, "auth": auth})

    @http.route(
        "/social_push_notifications/service_worker.js",
        type="http",
        auth="public",
        methods=["GET"],
        sitemap=False,
    )
    def service_worker(self, **kwargs):
        with file_open(
            "social_push_notifications/static/src/js/service_worker.js", "rb"
        ) as handle:
            content = handle.read().decode("utf-8")
        return request.make_response(
            content,
            headers=[
                ("Content-Type", "application/javascript; charset=utf-8"),
                ("Service-Worker-Allowed", "/"),
                ("Cache-Control", "no-cache"),
                ("X-Content-Type-Options", "nosniff"),
            ],
        )

    @http.route(
        "/social_push_notifications/get_vapid_public_key",
        type="jsonrpc",
        auth="public",
    )
    def get_vapid_public_key(self, **kwargs):
        _private_key, public_key = (
            request.env["ir.config_parameter"].sudo()._get_vapid_keys()
        )
        return public_key

    @http.route(
        "/social_push_notifications/get_notification_request_config",
        type="http",
        auth="public",
        methods=["GET"],
        website=True,
        sitemap=False,
    )
    def get_notification_request_config(self, **kwargs):
        website = self._get_site()
        config = website._get_push_notification_config() if website else {}
        response = request.make_json_response(config)
        response.headers["Cache-Control"] = "public, max-age=604800"
        return response

    @http.route(
        "/social_push_notifications/save_push_subscription",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def save_push_subscription(
        self,
        endpoint=None,
        keys=None,
        vapid_public_key=None,
        previous_endpoint=None,
        subscription=None,
        **kwargs
    ):
        if isinstance(subscription, dict):
            endpoint = endpoint or subscription.get("endpoint")
            keys = keys if keys is not None else subscription.get("keys")
            previous_endpoint = (
                previous_endpoint or subscription.get("previousEndpoint")
            )
        if not endpoint and kwargs.get("endpoint"):
            endpoint = kwargs.get("endpoint")
        if not isinstance(endpoint, str) or not endpoint.startswith(("http://", "https://")):
            raise UserError(_("The browser push endpoint is invalid."))
        keys_json = self._get_subscription_json(keys)
        params = request.env["ir.config_parameter"].sudo()
        _private_key, current_public_key = params._get_vapid_keys()
        if vapid_public_key and vapid_public_key != current_public_key:
            raise UserError(
                _(
                    "This push subscription uses an outdated application key. "
                    "Reload the page and try again."
                )
            )
        visitor = request.env["ir.http"]._get_visitor_from_request(force_create=True)
        if not visitor:
            access_token = request.env["website.visitor"].sudo()._get_access_token()
            website = self._get_site()
            visitor = request.env["website.visitor"].sudo().create(
                {
                    "access_token": access_token,
                    "website_id": website.id if website else False,
                }
            )
        website = self._get_site()
        if website and not visitor.website_id:
            visitor.sudo().write({"website_id": website.id})
        Subscription = request.env["website.visitor.push.subscription"].sudo()
        existing = Subscription.search([("endpoint", "=", endpoint)], limit=1)
        if previous_endpoint and previous_endpoint != endpoint:
            Subscription.search(
                [
                    ("endpoint", "=", previous_endpoint),
                    ("website_visitor_id", "=", visitor.id),
                ]
            ).unlink()
        if existing:
            existing.write({"keys": keys_json, "website_visitor_id": visitor.id})
            record = existing
        else:
            record = Subscription.create(
                {
                    "endpoint": endpoint,
                    "keys": keys_json,
                    "website_visitor_id": visitor.id,
                }
            )
        return {"success": True, "id": record.id}

    @http.route(
        "/social_push_notifications/unregister_push_subscription",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def unregister_push_subscription(self, endpoint=None, **kwargs):
        if not endpoint and kwargs.get("endpoint"):
            endpoint = kwargs.get("endpoint")
        if not isinstance(endpoint, str) or not endpoint:
            return False
        Subscription = request.env["website.visitor.push.subscription"].sudo()
        Subscription.search([("endpoint", "=", endpoint)]).unlink()
        return True

    @http.route(
        "/social_push_notifications/fetch_push_configuration",
        type="jsonrpc",
        auth="public",
        website=True,
    )
    def fetch_push_configuration(self, **kwargs):
        website = self._get_site()
        config = website._get_push_notification_config() if website else {"enabled": False}
        _private_key, public_key = (
            request.env["ir.config_parameter"].sudo()._get_vapid_keys()
        )
        config.update(
            {
                "vapid_public_key": public_key,
                "service_worker_url": "/social_push_notifications/service_worker.js",
            }
        )
        return config
