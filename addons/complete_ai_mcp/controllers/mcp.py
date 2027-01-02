# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""HTTP endpoint for external MCP clients: POST /mcp/1.

Transport: Streamable HTTP, JSON response mode. One JSON-RPC 2.0 message per
POST; content-type application/json; 202 with an empty body for accepted
notifications; GET and DELETE answer 405 (no server-initiated SSE stream).
Auth: `Authorization: Bearer <key>` or `X-API-Key: <key>`. The endpoint
rejects requests when the server is disabled in settings.
"""

from __future__ import annotations

import json
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

MCP_ENDPOINT = "/mcp/1"


class CompleteAiMcpController(http.Controller):
    @http.route(
        MCP_ENDPOINT, type="http", auth="public", methods=["POST"], csrf=False, save_session=False
    )
    def mcp_post(self, **kwargs):
        return self._handle_post()

    @http.route(
        MCP_ENDPOINT, type="http", auth="public", methods=["GET"], csrf=False, save_session=False
    )
    def mcp_get(self, **kwargs):
        return self._method_not_allowed()

    @http.route(
        MCP_ENDPOINT, type="http", auth="public", methods=["DELETE"], csrf=False, save_session=False
    )
    def mcp_delete(self, **kwargs):
        return self._method_not_allowed()

    @staticmethod
    def _json(payload, status: int = 200):
        return request.make_json_response(payload, status=status)

    def _method_not_allowed(self):
        return self._json(
            {
                "jsonrpc": "2.0",
                "id": None,
                "error": {
                    "code": -32600,
                    "message": "Method Not Allowed: use POST for JSON-RPC messages.",
                },
            },
            status=405,
        )

    def _remote_addr(self) -> str:
        try:
            return request.httprequest.remote_addr or ""
        except Exception:  # noqa: BLE001
            return ""

    def _extract_key(self) -> str:
        headers = request.httprequest.headers
        auth = headers.get("Authorization") or ""
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        return (headers.get("X-API-Key") or "").strip()

    def _check_origin(self, mcp) -> bool:
        origin = (request.httprequest.headers.get("Origin") or "").strip().lower()
        if not origin:
            return True
        allowed = mcp.get_allowed_origins()
        return origin in allowed

    def _handle_post(self):
        mcp = request.env["complete.ai.mcp"].sudo()
        if not mcp.is_enabled():
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "MCP server is disabled."},
                },
                status=403,
            )
        if not self._check_origin(mcp):
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Origin not allowed."},
                },
                status=403,
            )
        raw_key = self._extract_key()
        token = mcp._authenticate(raw_key)
        if not token:
            mcp._log(
                token=None,
                method="",
                status="denied",
                error_message="Missing or invalid API key",
                remote_addr=self._remote_addr(),
            )
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {
                        "code": -32001,
                        "message": "Unauthorized: missing or invalid API key.",
                    },
                },
                status=401,
            )
        raw_body = request.httprequest.get_data(as_text=True) or ""
        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            mcp._log(
                token=token,
                method="",
                status="invalid",
                error_message="Invalid JSON body",
                remote_addr=self._remote_addr(),
            )
            return self._json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error: body must be valid JSON."},
                },
                status=400,
            )
        protocol_header = request.httprequest.headers.get("MCP-Protocol-Version") or ""
        response = mcp.handle_request(
            payload, token, remote_addr=self._remote_addr(), protocol_header=protocol_header
        )
        if not response:
            # JSON-RPC notification: accepted, no body.
            return request.make_response(
                "", headers=[("Content-Type", "application/json")], status=202
            )
        return self._json(response, status=200)
