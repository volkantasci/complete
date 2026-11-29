# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Webhook receiver for completed OCR jobs from odoo-ai-gateway."""

from __future__ import annotations

import json

from odoo import http
from odoo.http import Response, request


class CompleteOcrWebhookController(http.Controller):
    @http.route(
        "/complete_ocr/request_done/<string:token>",
        type="http",
        auth="public",
        methods=["POST", "GET"],
        csrf=False,
    )
    def request_done(self, token: str, **kwargs):
        """Receive completion notification for an OCR document token."""
        status_code, body = request.env["complete.ocr.job"].sudo().handle_webhook_token(token)
        return Response(
            json.dumps(body),
            status=status_code,
            content_type="application/json",
        )
