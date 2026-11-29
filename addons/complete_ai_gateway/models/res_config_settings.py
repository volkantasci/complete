# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Settings fields for Complete AI Gateway."""

from __future__ import annotations

from odoo import _, fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    complete_ai_endpoint = fields.Char(
        string="AI Gateway URL",
        config_parameter="complete_ai_gateway.endpoint",
        help="Base URL of your self-hosted odoo-ai-gateway (e.g. http://odoo-ai-gateway:8000).",
    )
    complete_ai_timeout = fields.Integer(
        string="Request Timeout (seconds)",
        config_parameter="complete_ai_gateway.timeout",
        default=60,
        help="HTTP timeout for synchronous gateway calls (5 to 300 seconds).",
    )
    complete_ai_webhook_base_url = fields.Char(
        string="Webhook Callback Base URL",
        config_parameter="complete_ai_gateway.webhook_base_url",
        help=(
            "Optional base URL Odoo advertises to the gateway for async and OCR callbacks. "
            "Defaults to web.base.url when empty."
        ),
    )
    complete_ai_webhook_secret = fields.Char(
        string="Webhook HMAC Secret",
        config_parameter="complete_ai_gateway.webhook_secret",
        help=(
            "Shared HMAC-SHA256 secret used to verify async completion callbacks from "
            "odoo-ai-gateway. Generated automatically if left blank."
        ),
    )

    def action_complete_ai_test_connection(self):
        """Test connectivity to the configured AI gateway and report capabilities."""
        self.ensure_one()
        self.set_values()
        gateway = self.env["complete.ai.gateway"]
        try:
            status = gateway.health_check()
        except UserError as exc:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("AI Gateway Connection Failed"),
                    "message": str(exc),
                    "type": "danger",
                    "sticky": True,
                },
            }

        provider = status.get("provider") or "unknown"
        model = status.get("model") or "default"
        features = []
        if status.get("ocr_enabled"):
            doc_types = ", ".join(status.get("ocr_doc_types") or ["invoice"])
            features.append(f"OCR ({doc_types})")
        if status.get("olg_enabled", True):
            features.append("OLG")
        if status.get("embeddings_enabled"):
            features.append("Embeddings")
        if status.get("transcription_enabled"):
            features.append("Transcription")
        feature_summary = ", ".join(features) if features else _("Chat")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("AI Gateway Connected"),
                "message": _(
                    "Status: %(status)s | Provider: %(provider)s (%(model)s) | "
                    "Features: %(features)s",
                    status=status.get("status", "ok"),
                    provider=provider,
                    model=model,
                    features=feature_summary,
                ),
                "type": "success",
                "sticky": False,
            },
        }
