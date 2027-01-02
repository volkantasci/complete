# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""MCP server logic: JSON-RPC 2.0 dispatch, tool listing and tool execution.

The MCP protocol (https://modelcontextprotocol.io/specification/2025-06-18)
defines JSON-RPC 2.0 messages over a transport; this module implements the
'Streamable HTTP' JSON mode (one POST per JSON-RPC message, application/json
response; GET and DELETE return 405). Supported methods:

- initialize / notifications/initialized / ping
- tools/list (paginated with cursor/nextCursor)
- tools/call (tools named <action>_<model>: search_/read_/create_/update_)

Every tool call runs with the API key's user record rules and with the key's
company restriction applied through a filtered environment.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

PARAM_ENABLED = "complete_ai_mcp.enabled"
PARAM_RATE_LIMIT = "complete_ai_mcp.rate_limit"
PARAM_ALLOWED_ORIGINS = "complete_ai_mcp.allowed_origins"

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_PROTOCOL_VERSIONS = {"2025-03-26", "2025-06-18", "2024-11-05"}
SERVER_NAME = "complete-ai-mcp"
SERVER_VERSION = "20.0.1.0.0"
PAGE_SIZE = 20
SEARCH_LIMIT_HARD_CAP = 100
MAX_DOMAIN_DEPTH = 6
MAX_PARAMS_SUMMARY = 2000

JSONRPC_PARSE_ERROR = -32700
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_INTERNAL_ERROR = -32603

ALLOWED_DOMAIN_OPERATORS = {
    "=",
    "!=",
    ">",
    ">=",
    "<",
    "<=",
    "like",
    "not like",
    "ilike",
    "not ilike",
    "=like",
    "=ilike",
    "in",
    "not in",
    "child_of",
    "parent_of",
    "any!",
    "not any!",
}
ALLOWED_DOMAIN_LEAVES = {"|", "&", "!"}


class McpError(Exception):
    """Protocol or tool error carrying a JSON-RPC code and message."""

    def __init__(self, code: int, message: str, *, tool_error: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.tool_error = tool_error


def _normalize_value(value: Any) -> Any:
    """Make ORM field values JSON serialisable."""
    if isinstance(value, models.BaseModel):
        record = value
        return {
            "id": record.id,
            "display_name": record.display_name if hasattr(record, "display_name") else str(record),
        }
    if isinstance(value, (int, float, bool, str)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [_normalize_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _normalize_value(item) for key, item in value.items()}
    return str(value)


def _serialize_record(record, field_names: list[str]) -> dict[str, Any]:
    values: dict[str, Any] = {"id": record.id, "display_name": record.display_name}
    for name in field_names:
        field = record._fields.get(name)
        if not field:
            continue
        try:
            value = record[name]
        except Exception:  # noqa: BLE001 - a single unreadable field must not fail the record
            continue
        if isinstance(value, models.BaseModel):
            if field.type == "many2one":
                values[name] = (
                    {"id": value.id, "display_name": value.display_name} if value else None
                )
            else:
                values[name] = [
                    {"id": item.id, "display_name": item.display_name} for item in value
                ]
        else:
            values[name] = _normalize_value(value)
    return values


def _validate_domain(domain: Any, allowed_fields: set[str], depth: int = 0) -> list:
    """Validate an Odoo-style domain: a list of conditions and the |, &, ! operators.

    Only declared leaf fields are accepted; dict conditions are rejected.
    """
    if depth > MAX_DOMAIN_DEPTH:
        raise McpError(JSONRPC_INVALID_PARAMS, "Domain is nested too deeply.")
    if not isinstance(domain, (list, tuple)):
        raise McpError(JSONRPC_INVALID_PARAMS, "Domain must be a list.")
    normalized = []
    for item in domain:
        if isinstance(item, str):
            if item not in ALLOWED_DOMAIN_LEAVES:
                raise McpError(JSONRPC_INVALID_PARAMS, f"Unsupported domain operator: {item!r}")
            normalized.append(item)
            continue
        if isinstance(item, (list, tuple)) and len(item) == 3:
            field_name, operator, value = item
            if not isinstance(field_name, str) or field_name not in allowed_fields:
                raise McpError(
                    JSONRPC_INVALID_PARAMS, f"Field not allowed in domain: {field_name!r}"
                )
            if not isinstance(operator, str) or operator not in ALLOWED_DOMAIN_OPERATORS:
                raise McpError(JSONRPC_INVALID_PARAMS, f"Unsupported domain operator: {operator!r}")
            normalized.append([field_name, operator, value])
            continue
        if isinstance(item, (list, tuple)):
            normalized.append(_validate_domain(list(item), allowed_fields, depth + 1))
            continue
        raise McpError(JSONRPC_INVALID_PARAMS, f"Unsupported domain element: {item!r}")
    return normalized


def _domain_summary(domain: list) -> str:
    try:
        return json.dumps(domain, ensure_ascii=False, default=str)[:500]
    except (TypeError, ValueError):
        return str(domain)[:500]


class CompleteAiMcp(models.AbstractModel):
    _name = "complete.ai.mcp"
    _description = "Complete AI MCP Server"

    # ------------------------------------------------------------------
    # Parameters / configuration
    # ------------------------------------------------------------------
    @api.model
    def _get_params(self):
        return self.env["ir.config_parameter"].sudo()

    @api.model
    def is_enabled(self) -> bool:
        raw = self._get_params().get_str(PARAM_ENABLED) or ""
        return raw.strip().lower() in {"1", "true", "yes", "on"}

    @api.model
    def get_rate_limit(self) -> int:
        try:
            value = int(self._get_params().get_str(PARAM_RATE_LIMIT) or 60)
        except ValueError:
            value = 60
        return max(0, value)

    @api.model
    def get_allowed_origins(self) -> set[str]:
        raw = self._get_params().get_str(PARAM_ALLOWED_ORIGINS) or ""
        return {item.strip().lower() for item in raw.split(",") if item.strip()}

    @api.model
    def _get_models(self):
        return self.env["complete.ai.mcp.model"].sudo().search([("active", "=", True)])

    @api.model
    def _get_model_entry(self, model_name: str):
        return (
            self.env["complete.ai.mcp.model"]
            .sudo()
            .search([("model_name", "=", model_name), ("active", "=", True)], limit=1)
        )

    @api.model
    def _effective_entries(self, token):
        """Entries this key may use: its own allow-list, else the global one."""
        all_entries = self._get_models()
        if token and token.allowed_model_ids:
            return all_entries.filtered(lambda e: e in token.allowed_model_ids)
        return all_entries

    @api.model
    def _tool_map(self, token) -> dict[str, tuple[Any, str]]:
        """Map exposed tool name -> (entry, action)."""
        mapping: dict[str, tuple[Any, str]] = {}
        for entry in self._effective_entries(token):
            slug = entry.model_name.replace(".", "_")
            if entry.allow_read:
                mapping[f"search_{slug}"] = (entry, "search")
                mapping[f"read_{slug}"] = (entry, "read")
            if entry.allow_create and (not token or token.allow_write):
                mapping[f"create_{slug}"] = (entry, "create")
            if entry.allow_update and (not token or token.allow_write):
                mapping[f"update_{slug}"] = (entry, "update")
        return mapping

    # ------------------------------------------------------------------
    # Auth / rate limits / audit
    # ------------------------------------------------------------------
    @api.model
    def _authenticate(self, raw_key: str):
        return self.env["complete.ai.mcp.token"]._lookup_by_key(raw_key)

    @api.model
    def _rate_limit_allowed(self, token) -> bool:
        limit = token.rate_limit or self.get_rate_limit()
        if limit <= 0:
            return True
        since = fields.Datetime.subtract(fields.Datetime.now(), minutes=1)
        count = (
            self.env["complete.ai.mcp.log"]
            .sudo()
            .search_count(
                [
                    ("token_id", "=", token.id),
                    ("create_date", ">=", since),
                    ("method", "=", "tools/call"),
                ]
            )
        )
        return count < limit

    @api.model
    def _log(
        self,
        *,
        token=None,
        method: str = "",
        tool_name: str = "",
        model_name: str = "",
        status: str = "success",
        params: Any = None,
        result: Any = None,
        error_message: str = "",
        duration_ms: int = 0,
        remote_addr: str = "",
    ) -> None:
        company = token.company_id if token and token.company_id else self.env.company
        params_summary = ""
        if params is not None:
            try:
                params_summary = json.dumps(params, ensure_ascii=False, default=str)[
                    :MAX_PARAMS_SUMMARY
                ]
            except (TypeError, ValueError):
                params_summary = str(params)[:MAX_PARAMS_SUMMARY]
        result_summary = ""
        if result is not None:
            try:
                result_summary = json.dumps(result, ensure_ascii=False, default=str)[
                    :MAX_PARAMS_SUMMARY
                ]
            except (TypeError, ValueError):
                result_summary = str(result)[:MAX_PARAMS_SUMMARY]
        self.env["complete.ai.mcp.log"].sudo().create(
            {
                "company_id": company.id,
                "user_id": token.user_id.id if token and token.user_id else self.env.uid,
                "client_name": getattr(token, "name", False) if token else False,
                "token_id": token.id if token else False,
                "method": method or False,
                "tool_name": tool_name or False,
                "model_name": model_name or False,
                "status": status,
                "params_summary": params_summary,
                "result_summary": result_summary,
                "error_message": (error_message or "")[:2000],
                "duration_ms": max(0, int(duration_ms)),
                "remote_addr": remote_addr or False,
            }
        )

    @api.model
    def _env_for_token(self, token):
        """Return an environment running as the key user, restricted to its company."""
        user = token.user_id or self.env.user
        context = dict(self.env.context)
        if token.company_id:
            context["allowed_company_ids"] = [token.company_id.id]
            context["company_id"] = token.company_id.id
        return self.env(user=user, context=context)

    # ------------------------------------------------------------------
    # JSON-RPC entry point
    # ------------------------------------------------------------------
    @api.model
    def handle_request(
        self, payload: Any, token, *, remote_addr: str = "", protocol_header: str = ""
    ) -> dict:
        """Process one JSON-RPC 2.0 message and return the response dict.

        Returns an empty dict for notifications (no response body).
        """
        started = time.monotonic()
        method = ""
        tool_name = ""
        model_name = ""
        params = None
        if not isinstance(payload, dict):
            self._log(
                token=token,
                method="",
                status="invalid",
                error_message="JSON-RPC payload must be an object",
                remote_addr=remote_addr,
            )
            return self._error(
                None, JSONRPC_INVALID_REQUEST, "Invalid Request: payload must be a JSON object."
            )
        request_id = payload.get("id")
        method = payload.get("method") if isinstance(payload.get("method"), str) else ""
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        is_notification = "id" not in payload
        if payload.get("jsonrpc") != "2.0" or not method:
            response = self._error(
                request_id,
                JSONRPC_INVALID_REQUEST,
                "Invalid Request: jsonrpc must be 2.0 and method a string.",
            )
            self._finish_log(
                token,
                method,
                tool_name,
                model_name,
                "invalid",
                params,
                None,
                "Invalid JSON-RPC request",
                started,
                remote_addr,
            )
            return {} if is_notification else response
        if method in {"tools/call"}:
            tool_name = str(params.get("name") or "")
        try:
            if method == "initialize":
                result = self._initialize(params)
            elif method in {"notifications/initialized", "notifications/cancelled"}:
                self._finish_log(
                    token,
                    method,
                    tool_name,
                    model_name,
                    "success",
                    params,
                    None,
                    "",
                    started,
                    remote_addr,
                )
                return {}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = self._tools_list(params, token)
            elif method == "tools/call":
                result = self._tools_call(params, token)
                entry = self._tool_map(token).get(tool_name)
                model_name = entry[0].model_name if entry else ""
            else:
                self._finish_log(
                    token,
                    method,
                    tool_name,
                    model_name,
                    "error",
                    params,
                    None,
                    f"Method not found: {method}",
                    started,
                    remote_addr,
                )
                return self._error(
                    request_id, JSONRPC_METHOD_NOT_FOUND, f"Method not found: {method}"
                )
            self._finish_log(
                token,
                method,
                tool_name,
                model_name,
                "success",
                params,
                result,
                "",
                started,
                remote_addr,
            )
            return {} if is_notification else {"jsonrpc": "2.0", "id": request_id, "result": result}
        except McpError as exc:
            self._finish_log(
                token,
                method,
                tool_name,
                model_name,
                "error",
                params,
                None,
                exc.message,
                started,
                remote_addr,
            )
            return {} if is_notification else self._error(request_id, exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001 - never leak a traceback to clients
            _logger.exception("MCP %s failed", method)
            self._finish_log(
                token,
                method,
                tool_name,
                model_name,
                "error",
                params,
                None,
                str(exc),
                started,
                remote_addr,
            )
            return (
                {}
                if is_notification
                else self._error(request_id, JSONRPC_INTERNAL_ERROR, f"Internal error: {exc}")
            )

    def _finish_log(
        self,
        token,
        method,
        tool_name,
        model_name,
        status,
        params,
        result,
        error,
        started,
        remote_addr,
    ):
        duration_ms = int((time.monotonic() - started) * 1000)
        self._log(
            token=token,
            method=method,
            tool_name=tool_name,
            model_name=model_name,
            status=status,
            params=params,
            result=result,
            error_message=error,
            duration_ms=duration_ms,
            remote_addr=remote_addr,
        )
        if status == "success" and method in {"initialize", "tools/list", "tools/call"} and token:
            token.sudo().write(
                {"last_used": fields.Datetime.now(), "request_count": token.request_count + 1}
            )

    @staticmethod
    def _error(request_id, code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}

    # ------------------------------------------------------------------
    # MCP methods
    # ------------------------------------------------------------------
    @api.model
    def _initialize(self, params: dict) -> dict:
        requested = params.get("protocolVersion") if isinstance(params, dict) else None
        negotiated = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION
        return {
            "protocolVersion": negotiated,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Odoo MCP server: use the exposed search/read/create/update tools on "
                "the allow-listed models. Every call is authenticated by API key and "
                "limited to the key's allowed models and fields."
            ),
        }

    @api.model
    def _tool_definitions(self, token) -> list[dict]:
        tools: list[dict] = []
        for tool_name, (entry, action) in sorted(self._tool_map(token).items()):
            readable, writable = entry._resolved_fields()
            if action == "search":
                tools.append(
                    {
                        "name": tool_name,
                        "title": f"Search {entry.name}",
                        "description": (
                            f"Search {entry.name} ({entry.model_name}) records by domain "
                            "and return up to max_read_limit records."
                        ),
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "domain": {
                                    "type": "array",
                                    "description": (
                                        "Odoo domain: list of [field, operator, value] conditions "
                                        "and '|', '&', '!' operators. Allowed fields: "
                                        + ", ".join(readable)
                                    ),
                                    "items": {"type": ["array", "string"]},
                                },
                                "limit": {
                                    "type": "integer",
                                    "minimum": 1,
                                    "maximum": entry.max_read_limit,
                                },
                                "order": {
                                    "type": "string",
                                    "description": "Optional sort, e.g. 'id desc'.",
                                },
                                "fields": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "Optional subset of allowed fields: "
                                    + ", ".join(readable),
                                },
                            },
                            "additionalProperties": False,
                        },
                        "annotations": {
                            "readOnlyHint": True,
                            "destructiveHint": False,
                            "openWorldHint": False,
                        },
                    }
                )
            elif action == "read":
                tools.append(
                    {
                        "name": tool_name,
                        "title": f"Read {entry.name}",
                        "description": f"Read one {entry.name} ({entry.model_name}) record by id.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "id": {
                                    "type": "integer",
                                    "description": f"Record id of {entry.model_name}.",
                                },
                                "fields": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["id"],
                            "additionalProperties": False,
                        },
                        "annotations": {
                            "readOnlyHint": True,
                            "destructiveHint": False,
                            "openWorldHint": False,
                        },
                    }
                )
            elif action == "create":
                tools.append(
                    {
                        "name": tool_name,
                        "title": f"Create {entry.name}",
                        "description": (
                            f"Create a {entry.name} ({entry.model_name}) record. "
                            f"Allowed fields: {', '.join(writable)}."
                        ),
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "values": {"type": "object", "additionalProperties": True},
                                "fields": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["values"],
                            "additionalProperties": False,
                        },
                        "annotations": {
                            "readOnlyHint": False,
                            "destructiveHint": False,
                            "openWorldHint": False,
                        },
                    }
                )
            elif action == "update":
                tools.append(
                    {
                        "name": tool_name,
                        "title": f"Update {entry.name}",
                        "description": (
                            f"Update fields of one {entry.name} ({entry.model_name}) record. "
                            f"Allowed fields: {', '.join(writable)}."
                        ),
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "integer"},
                                "values": {"type": "object", "additionalProperties": True},
                                "fields": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["id", "values"],
                            "additionalProperties": False,
                        },
                        "annotations": {
                            "readOnlyHint": False,
                            "destructiveHint": True,
                            "openWorldHint": False,
                        },
                    }
                )
        return tools

    def _tools_list(self, params: dict, token) -> dict:
        tools = self._tool_definitions(token)
        cursor = params.get("cursor") if isinstance(params, dict) else None
        start = 0
        if cursor:
            try:
                start = int(cursor)
            except (TypeError, ValueError) as exc:
                raise McpError(JSONRPC_INVALID_PARAMS, "Invalid cursor.") from exc
            if start < 0:
                raise McpError(JSONRPC_INVALID_PARAMS, "Invalid cursor.")
        page = tools[start : start + PAGE_SIZE]
        result = {"tools": page}
        if start + PAGE_SIZE < len(tools):
            result["nextCursor"] = str(start + PAGE_SIZE)
        return result

    def _tools_call(self, params: dict, token) -> dict:
        if not isinstance(params, dict):
            raise McpError(JSONRPC_INVALID_PARAMS, "params must be an object.")
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str) or not name:
            raise McpError(JSONRPC_INVALID_PARAMS, "Tool name is required.")
        if not isinstance(arguments, dict):
            raise McpError(JSONRPC_INVALID_PARAMS, "Tool arguments must be an object.")
        mapping = self._tool_map(token)
        if name not in mapping:
            known = self._effective_entries(token)
            if any(name.endswith("_" + entry.model_name.replace(".", "_")) for entry in known):
                raise McpError(
                    JSONRPC_INVALID_PARAMS,
                    f"Tool {name} is not permitted for this API key "
                    "(write disabled or action not allowed).",
                )
            raise McpError(JSONRPC_INVALID_PARAMS, f"Unknown tool: {name}")
        if not self._rate_limit_allowed(token):
            self._log(
                token=token,
                method="tools/call",
                tool_name=name,
                model_name=mapping[name][0].model_name,
                status="denied",
                params=arguments,
                error_message="Rate limit exceeded",
            )
            return self._tool_result(
                {
                    "error": "Rate limit exceeded. Try again later.",
                },
                is_error=True,
            )
        entry, action = mapping[name]
        env = self._env_for_token(token)
        handler = getattr(self, f"_tool_{action}")
        try:
            data = handler(env, entry, arguments)
        except McpError as exc:
            return self._tool_result({"error": exc.message}, is_error=True)
        except (AccessError, UserError) as exc:
            return self._tool_result({"error": str(exc)}, is_error=True)
        return self._tool_result(data)

    @staticmethod
    def _tool_result(data: Any, *, is_error: bool = False) -> dict:
        payload = data if isinstance(data, dict) else {"result": data}
        text = json.dumps(payload, ensure_ascii=False, default=str)
        return {
            "content": [{"type": "text", "text": text}],
            "structuredContent": payload,
            **({"isError": True} if is_error else {}),
        }

    # ------------------------------------------------------------------
    # Tool implementations
    # ------------------------------------------------------------------
    def _allowed_readable(self, entry, arguments: dict) -> list[str]:
        readable, _writable = entry._resolved_fields()
        requested = arguments.get("fields")
        if requested is None:
            return readable
        if not isinstance(requested, list) or not all(isinstance(item, str) for item in requested):
            raise McpError(JSONRPC_INVALID_PARAMS, "fields must be a list of field names.")
        disallowed = [name for name in requested if name not in readable]
        if disallowed:
            raise McpError(JSONRPC_INVALID_PARAMS, f"Fields not allowed: {', '.join(disallowed)}")
        return [name for name in readable if name in requested] or readable

    def _tool_search(self, env, entry, arguments: dict) -> dict:
        model = env[entry.model_name] if entry.model_name in env else None
        if model is None:
            raise McpError(JSONRPC_INVALID_PARAMS, f"Model {entry.model_name} is not available.")
        readable, _writable = entry._resolved_fields()
        domain = arguments.get("domain", [])
        if domain is None:
            domain = []
        allowed_fields = set(readable) | {"id", "display_name"}
        validated_domain = _validate_domain(domain, allowed_fields)
        limit = arguments.get("limit", entry.max_read_limit)
        try:
            limit = int(limit)
        except (TypeError, ValueError) as exc:
            raise McpError(JSONRPC_INVALID_PARAMS, "limit must be an integer.") from exc
        if limit < 1:
            raise McpError(JSONRPC_INVALID_PARAMS, "limit must be at least 1.")
        limit = min(limit, entry.max_read_limit, SEARCH_LIMIT_HARD_CAP)
        order = arguments.get("order")
        if order is not None:
            if not isinstance(order, str):
                raise McpError(JSONRPC_INVALID_PARAMS, "order must be a string.")
            order = self._validate_order(order, allowed_fields)
        fields_list = self._allowed_readable(entry, arguments)
        records = model.search(validated_domain, limit=limit, order=order or None)
        return {
            "model": entry.model_name,
            "count": len(records),
            "records": [_serialize_record(record, fields_list) for record in records],
        }

    @staticmethod
    def _validate_order(order: str, allowed_fields: set[str]) -> str:
        parts = []
        for chunk in order.split(","):
            tokens = chunk.strip().split()
            if not tokens:
                continue
            name = tokens[0]
            if name not in allowed_fields:
                raise McpError(JSONRPC_INVALID_PARAMS, f"Order field not allowed: {name!r}")
            direction = tokens[1].lower() if len(tokens) > 1 else "asc"
            if direction not in {"asc", "desc"} or len(tokens) > 2:
                raise McpError(JSONRPC_INVALID_PARAMS, f"Invalid order clause: {chunk!r}")
            parts.append(f"{name} {direction}")
        return ", ".join(parts)

    def _tool_read(self, env, entry, arguments: dict) -> dict:
        model = env[entry.model_name] if entry.model_name in env else None
        if model is None:
            raise McpError(JSONRPC_INVALID_PARAMS, f"Model {entry.model_name} is not available.")
        record_id = arguments.get("id")
        try:
            record_id = int(record_id)
        except (TypeError, ValueError) as exc:
            raise McpError(JSONRPC_INVALID_PARAMS, "id must be an integer.") from exc
        fields_list = self._allowed_readable(entry, arguments)
        record = model.browse(record_id).exists()
        if not record:
            raise McpError(
                JSONRPC_INVALID_PARAMS,
                f"{entry.model_name} record {record_id} not found or not accessible.",
            )
        record.check_access("read")
        return {"model": entry.model_name, "record": _serialize_record(record, fields_list)}

    def _validate_write_values(self, entry, values: Any, action: str) -> dict:
        if not isinstance(values, dict) or not values:
            raise McpError(JSONRPC_INVALID_PARAMS, "values must be a non-empty object.")
        _readable, writable = entry._resolved_fields()
        allowed = set(writable)
        if action == "create":
            required = [
                name
                for name in allowed
                if entry._get_model()._fields[name].required
                and not entry._get_model()._fields[name].compute
            ]
            missing = [name for name in required if name not in values]
            if missing:
                raise McpError(
                    JSONRPC_INVALID_PARAMS, f"Missing required fields: {', '.join(missing)}"
                )
        disallowed = [name for name in values if name not in allowed]
        if disallowed:
            raise McpError(
                JSONRPC_INVALID_PARAMS, f"Fields not allowed for {action}: {', '.join(disallowed)}"
            )
        return dict(values)

    def _tool_create(self, env, entry, arguments: dict) -> dict:
        model = env[entry.model_name] if entry.model_name in env else None
        if model is None:
            raise McpError(JSONRPC_INVALID_PARAMS, f"Model {entry.model_name} is not available.")
        values = self._validate_write_values(entry, arguments.get("values"), "create")
        record = model.create(values)
        record.check_access("read")
        fields_list = self._allowed_readable(entry, arguments)
        return {
            "model": entry.model_name,
            "id": record.id,
            "record": _serialize_record(record, fields_list),
        }

    def _tool_update(self, env, entry, arguments: dict) -> dict:
        model = env[entry.model_name] if entry.model_name in env else None
        if model is None:
            raise McpError(JSONRPC_INVALID_PARAMS, f"Model {entry.model_name} is not available.")
        try:
            record_id = int(arguments.get("id"))
        except (TypeError, ValueError) as exc:
            raise McpError(JSONRPC_INVALID_PARAMS, "id must be an integer.") from exc
        values = self._validate_write_values(entry, arguments.get("values"), "update")
        record = model.browse(record_id).exists()
        if not record:
            raise McpError(
                JSONRPC_INVALID_PARAMS,
                f"{entry.model_name} record {record_id} not found or not accessible.",
            )
        record.check_access("write")
        record.write(values)
        fields_list = self._allowed_readable(entry, arguments)
        return {
            "model": entry.model_name,
            "id": record.id,
            "record": _serialize_record(record, fields_list),
        }
