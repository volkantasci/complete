# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""HTTP webhook receiver for async completion callbacks from odoo-ai-gateway."""

from __future__ import annotations

import json
import logging

from odoo import http
from odoo.http import Response, request

_logger = logging.getLogger(__name__)


class CompleteAiWebhookController(http.Controller):
    @http.route(
        "/complete_ai/completion_result_ready",
        type="http",
        auth="public",
        methods=["POST"],
        csrf=False,
    )
    def completion_result_ready(self, **kwargs):
        """Receive and verify an async completion callback from odoo-ai-gateway."""
        raw_body = request.httprequest.get_data(as_text=True) or ""
        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            return Response(
                json.dumps({"status": "invalid_json"}),
                status=400,
                content_type="application/json",
            )
        if not isinstance(payload, dict):
            return Response(
                json.dumps({"status": "invalid_payload"}),
                status=400,
                content_type="application/json",
            )

        status_code, body = request.env["complete.ai.request"].sudo()._handle_webhook_payload(
            payload
        )
        return Response(
            json.dumps(body),
            status=status_code,
            content_type="application/json",
        )
