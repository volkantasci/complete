# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import hmac
import json
import logging

from odoo import http
from odoo.exceptions import ValidationError
from odoo.http import request
from werkzeug.exceptions import NotFound

from ..models.domain_guard import (
    assert_domain_not_restricted,
    sanitize_webhook_create_values,
)

_logger = logging.getLogger(__name__)


class MarketingWebhookController(http.Controller):
    """Stateless JSON-2 endpoints for Webhook-triggered marketing campaigns."""

    def _lookup_campaign(self, campaign_id: int, uuid_token: str, *, require_running: bool):
        campaign = request.env["marketing.campaign"].sudo().browse(campaign_id)
        if not campaign.exists() or not campaign.active or campaign.enroll_type != "webhook":
            raise NotFound()
        stored_token = campaign.webhook_uuid or ""
        if not stored_token or not hmac.compare_digest(stored_token, str(uuid_token or "")):
            raise NotFound()
        if require_running and campaign.state != "running":
            raise NotFound()
        return campaign

    def _record_log(self, campaign, message: str, level: str = "INFO") -> None:
        if not campaign.webhook_log_calls:
            return
        try:
            request.env["ir.logging"].sudo().create({
                "name": f"mkauto.webhook.{campaign.id}",
                "type": "server",
                "dbname": request.env.cr.dbname,
                "level": level,
                "message": message,
                "path": "marketing_automation/controllers/webhook.py",
                "func": "_process_webhook",
                "line": "1",
            })
        except Exception:  # noqa: BLE001
            _logger.debug("Skipped webhook DB log write for campaign %s", campaign.id)

    def _process_payload(self, campaign, payload: dict) -> tuple[list[int], list[int]]:
        if not isinstance(payload, dict) or not payload:
            raise ValidationError(request.env._("Webhook JSON payload cannot be empty."))

        has_search = "search_domain" in payload and payload["search_domain"] is not None
        has_create = "create_values" in payload and payload["create_values"] is not None
        if not has_search and not has_create:
            raise ValidationError(
                request.env._("Payload must include 'search_domain' and/or 'create_values'.")
            )

        target_model = request.env[campaign.model_name].sudo()
        matched_ids: list[int] = []
        created_ids: list[int] = []

        if has_search:
            raw_dom = payload["search_domain"]
            if not isinstance(raw_dom, list):
                raise ValidationError(request.env._("'search_domain' must be a JSON list."))
            safe_dom = assert_domain_not_restricted(request.env, campaign.model_name, raw_dom)
            matched_ids = target_model.search(safe_dom).ids

        if not matched_ids and has_create:
            if not campaign.webhook_allow_create:
                raise ValidationError(
                    request.env._("Record creation is disabled on this webhook campaign.")
                )
            vals_batch = sanitize_webhook_create_values(
                request.env, campaign.model_name, payload["create_values"]
            )
            created_records = target_model.create(vals_batch)
            created_ids = created_records.ids

        enroll_ids = matched_ids or created_ids
        if enroll_ids:
            campaign.action_add_participants_manually(campaign.model_name, enroll_ids)
        return matched_ids, created_ids

    @http.route(
        "/mkauto/webhook/<int:campaign_id>/<string:uuid_token>",
        type="json2",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def webhook_enroll(self, campaign_id: int, uuid_token: str, **kwargs):
        campaign = self._lookup_campaign(campaign_id, uuid_token, require_running=True)
        payload = {k: v for k, v in kwargs.items() if k not in ("campaign_id", "uuid_token")}
        try:
            with request.env.cr.savepoint():
                matched_ids, created_ids = self._process_payload(campaign, payload)
        except Exception as exc:  # noqa: BLE001
            self._record_log(
                campaign, f"LIVE ERROR: {exc} | payload={json.dumps(payload)}", "ERROR"
            )
            return request.make_json_response(
                {"status": "error", "error": str(exc)}, status=500
            )
        self._record_log(
            campaign,
            f"LIVE OK: matched={len(matched_ids)} created={len(created_ids)}",
        )
        return {"status": "ok"}

    @http.route(
        "/mkauto/webhook/<int:campaign_id>/<string:uuid_token>/test",
        type="json2",
        auth="public",
        methods=["POST"],
        csrf=False,
        save_session=False,
    )
    def webhook_enroll_test(self, campaign_id: int, uuid_token: str, **kwargs):
        campaign = self._lookup_campaign(campaign_id, uuid_token, require_running=False)
        payload = {k: v for k, v in kwargs.items() if k not in ("campaign_id", "uuid_token")}
        class _DryRunRollback(Exception):
            """Sentinel used to force a clean savepoint rollback after dry-run evaluation."""

        matched_ids: list[int] = []
        created_ids: list[int] = []
        try:
            with request.env.cr.savepoint():
                matched_ids, created_ids = self._process_payload(campaign, payload)
                raise _DryRunRollback()
        except _DryRunRollback:
            pass
        except Exception as exc:  # noqa: BLE001
            self._record_log(campaign, f"TEST ERROR: {exc}", "ERROR")
            return request.make_json_response(
                {"status": "error", "error": str(exc)}, status=500
            )
        if campaign.state == "draft":
            msg = (
                f"Dry run succeeded (rolled back). "
                f"Matched IDs: {matched_ids}; Created IDs: {created_ids}."
            )
        else:
            msg = (
                f"Dry run succeeded (rolled back). "
                f"Matched count: {len(matched_ids)}; Created count: {len(created_ids)}."
            )
        self._record_log(campaign, f"TEST OK: {msg}")
        return {"status": "ok", "msg": msg}
