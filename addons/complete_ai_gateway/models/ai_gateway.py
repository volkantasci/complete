# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Gateway client, audit log, and async completion tracker for odoo-ai-gateway."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
from typing import Any
from urllib.parse import urlsplit

import requests
from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

PARAM_ENDPOINT = "complete_ai_gateway.endpoint"
PARAM_TIMEOUT = "complete_ai_gateway.timeout"
PARAM_WEBHOOK_SECRET = "complete_ai_gateway.webhook_secret"
PARAM_WEBHOOK_BASE = "complete_ai_gateway.webhook_base_url"

CALLBACK_METHOD_PREFIX = "_on_ai_completion_"
VALID_OCR_DOC_TYPES = frozenset({"invoice", "expense", "applicant", "bank_statement"})


def _extract_assistant_text(result: Any) -> str:
    """Flatten gateway assistant message content into plain text."""
    if isinstance(result, str):
        return result.strip()
    if not isinstance(result, dict):
        return ""
    if isinstance(result.get("content"), str):
        return result["content"].strip()
    if isinstance(result.get("content"), list):
        chunks = []
        for part in result["content"]:
            if isinstance(part, dict) and part.get("text"):
                chunks.append(str(part["text"]))
            elif isinstance(part, str):
                chunks.append(part)
        return "\n".join(chunks).strip()
    inner = result.get("result")
    if isinstance(inner, dict):
        return _extract_assistant_text(inner)
    return ""


class CompleteAiGateway(models.AbstractModel):
    _name = "complete.ai.gateway"
    _description = "Complete AI Gateway Client"

    @api.model
    def _get_endpoint(self) -> str:
        raw = (self.env["ir.config_parameter"].sudo().get_str(PARAM_ENDPOINT) or "").strip()
        if not raw:
            raise UserError(
                _(
                    "AI Gateway URL is not configured. Open Settings → General Settings → "
                    "Complete AI Gateway to configure it."
                )
            )
        parsed = urlsplit(raw)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise UserError(
                _("AI Gateway URL must start with http:// or https:// and include a host.")
            )
        return raw.rstrip("/")

    @api.model
    def _get_timeout(self) -> float:
        value = self.env["ir.config_parameter"].sudo().get_float(PARAM_TIMEOUT, 60.0)
        return max(5.0, min(300.0, float(value or 60.0)))

    @api.model
    def _get_webhook_base_url(self) -> str:
        params = self.env["ir.config_parameter"].sudo()
        raw = params.get_str(PARAM_WEBHOOK_BASE) or params.get_str("web.base.url") or ""
        return raw.strip().rstrip("/")

    @api.model
    def _get_webhook_secret(self) -> str:
        params = self.env["ir.config_parameter"].sudo()
        secret = (params.get_str(PARAM_WEBHOOK_SECRET) or "").strip()
        if not secret:
            secret = secrets.token_hex(32)
            params.set_str(PARAM_WEBHOOK_SECRET, secret)
        return secret

    @api.model
    def _compute_webhook_signature(
        self,
        request_uuid: str,
        llm_result: Any,
        llm_error: Any,
        secret: str | None = None,
    ) -> str:
        """Compute the exact HMAC-SHA256 digest used by odoo-ai-gateway."""
        key = secret if secret is not None else self._get_webhook_secret()
        message = repr(("odoo_ai-webhook", (request_uuid, llm_result, llm_error)))
        return hmac.new(key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()

    @api.model
    def _verify_webhook_signature(
        self,
        request_uuid: str,
        llm_result: Any,
        llm_error: Any,
        signature: str,
        secret: str | None = None,
    ) -> bool:
        if not isinstance(signature, str) or not signature:
            return False
        expected = self._compute_webhook_signature(
            request_uuid, llm_result, llm_error, secret=secret
        )
        return hmac.compare_digest(expected, signature)

    @api.model
    def _log_call(
        self,
        *,
        operation: str,
        endpoint_path: str,
        status: str,
        duration_ms: int,
        res_model: str | None = None,
        res_id: int | None = None,
        summary: str = "",
        error_message: str = "",
    ) -> None:
        self.env["complete.ai.log"].sudo().create(
            {
                "company_id": self.env.company.id,
                "user_id": self.env.uid,
                "operation": operation,
                "endpoint_path": endpoint_path,
                "status": status,
                "duration_ms": max(0, int(duration_ms)),
                "res_model": res_model or False,
                "res_id": res_id or 0,
                "summary": (summary or "")[:500],
                "error_message": (error_message or "")[:2000],
            }
        )

    @api.model
    def _http_get(
        self,
        path: str,
        *,
        operation: str = "health",
        timeout: float | None = None,
        allow_404: bool = False,
    ) -> dict[str, Any] | None:
        url = f"{self._get_endpoint()}{path}"
        started = time.monotonic()
        try:
            response = requests.get(url, timeout=timeout or self._get_timeout())
        except requests.RequestException as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                error_message=str(exc),
            )
            raise UserError(_("Could not reach AI Gateway: %s", exc)) from exc

        duration_ms = int((time.monotonic() - started) * 1000)
        if allow_404 and response.status_code == 404:
            return None
        if response.status_code >= 400:
            detail = (response.text or "")[:500]
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                error_message=f"HTTP {response.status_code}: {detail}",
            )
            raise UserError(
                _(
                    "AI Gateway returned HTTP %(code)s: %(detail)s",
                    code=response.status_code,
                    detail=detail,
                )
            )
        try:
            data = response.json()
        except ValueError as exc:
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                error_message="Invalid JSON response",
            )
            raise UserError(_("AI Gateway returned invalid JSON.")) from exc

        self._log_call(
            operation=operation,
            endpoint_path=path,
            status="success",
            duration_ms=duration_ms,
            summary=str(data.get("status", "ok")) if isinstance(data, dict) else "ok",
        )
        return data

    @api.model
    def _jsonrpc(
        self,
        path: str,
        params: dict[str, Any],
        *,
        operation: str,
        timeout: float | None = None,
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        url = f"{self._get_endpoint()}{path}"
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "params": params,
            "id": uuid.uuid4().hex,
        }
        started = time.monotonic()
        try:
            response = requests.post(
                url,
                json=payload,
                timeout=timeout or self._get_timeout(),
            )
        except requests.RequestException as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                res_model=res_model,
                res_id=res_id,
                error_message=str(exc),
            )
            raise UserError(_("Could not reach AI Gateway: %s", exc)) from exc

        duration_ms = int((time.monotonic() - started) * 1000)
        if response.status_code >= 400:
            detail = (response.text or "")[:500]
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                res_model=res_model,
                res_id=res_id,
                error_message=f"HTTP {response.status_code}: {detail}",
            )
            raise UserError(
                _(
                    "AI Gateway returned HTTP %(code)s: %(detail)s",
                    code=response.status_code,
                    detail=detail,
                )
            )
        try:
            envelope = response.json()
        except ValueError as exc:
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                res_model=res_model,
                res_id=res_id,
                error_message="Invalid JSON-RPC response",
            )
            raise UserError(_("AI Gateway returned an invalid JSON-RPC payload.")) from exc

        if isinstance(envelope, dict) and envelope.get("error"):
            err = envelope["error"]
            err_data = err.get("data") if isinstance(err, dict) else {}
            message = (
                (err_data.get("message") if isinstance(err_data, dict) else None)
                or (err.get("message") if isinstance(err, dict) else str(err))
                or _("Unknown AI Gateway error")
            )
            self._log_call(
                operation=operation,
                endpoint_path=path,
                status="error",
                duration_ms=duration_ms,
                res_model=res_model,
                res_id=res_id,
                error_message=str(message),
            )
            raise UserError(_("AI Gateway error: %s", message))

        result = envelope.get("result") if isinstance(envelope, dict) else {}
        if result is None:
            result = {}
        self._log_call(
            operation=operation,
            endpoint_path=path,
            status="success",
            duration_ms=duration_ms,
            res_model=res_model,
            res_id=res_id,
            summary=str(result.get("status", "ok")) if isinstance(result, dict) else "ok",
        )
        return result

    @api.model
    def health_check(self) -> dict[str, Any]:
        """Return merged /healthz and optional /capabilities metadata."""
        health = self._http_get("/healthz", operation="health", timeout=15.0) or {}
        caps = self._http_get(
            "/capabilities",
            operation="health",
            timeout=15.0,
            allow_404=True,
        )
        merged = dict(health)
        if isinstance(caps, dict):
            merged.update(caps)
        return merged

    @api.model
    def complete_sync(
        self,
        messages: list[dict[str, Any]],
        *,
        instructions: list[str] | None = None,
        schema: dict[str, Any] | None = None,
        usage: str = "chat",
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        """Call /api/odoo_ai/1/get_completions_sync and return extracted text + raw payload."""
        params: dict[str, Any] = {
            "messages": messages,
            "instructions": instructions or [],
            "usage": usage,
        }
        if schema is not None:
            params["schema"] = schema
        result = self._jsonrpc(
            "/api/odoo_ai/1/get_completions_sync",
            params,
            operation="complete_sync",
            res_model=res_model,
            res_id=res_id,
        )
        return {
            "text": _extract_assistant_text(result),
            "raw": result,
        }

    @api.model
    def complete_async(
        self,
        messages: list[dict[str, Any]],
        *,
        instructions: list[str] | None = None,
        callback_model: str | None = None,
        callback_method: str | None = None,
        callback_res_id: int | None = None,
        usage: str = "chat",
    ):
        """Dispatch an async completion request and track it in complete.ai.request."""
        if callback_method and not callback_method.startswith(CALLBACK_METHOD_PREFIX):
            raise UserError(
                _(
                    "Async callback methods must start with '%s'.",
                    CALLBACK_METHOD_PREFIX,
                )
            )
        request_uuid = uuid.uuid4().hex
        webhook_base = self._get_webhook_base_url()
        if not webhook_base:
            raise UserError(_("Configure web.base.url or Webhook Callback Base URL first."))
        webhook_secret = self._get_webhook_secret()

        ai_request = self.env["complete.ai.request"].sudo().create(
            {
                "request_uuid": request_uuid,
                "company_id": self.env.company.id,
                "user_id": self.env.uid,
                "state": "pending",
                "callback_model": callback_model or False,
                "callback_method": callback_method or False,
                "callback_res_id": callback_res_id or 0,
            }
        )
        params = {
            "request_uuid": request_uuid,
            "webhook_url": f"{webhook_base}/complete_ai/completion_result_ready",
            "webhook_secret": webhook_secret,
            "webhook_dbname": self.env.cr.dbname,
            "messages": messages,
            "instructions": instructions or [],
            "usage": usage,
        }
        try:
            self._jsonrpc(
                "/api/odoo_ai/1/get_completions",
                params,
                operation="complete_async",
                res_model=callback_model,
                res_id=callback_res_id,
            )
        except Exception as exc:
            ai_request.write({"state": "error", "error_message": str(exc)[:2000]})
            raise
        return ai_request

    @api.model
    def olg_chat(
        self,
        prompt: str,
        *,
        conversation_history: list[dict[str, Any]] | None = None,
        system_prompt: str | None = None,
        schema: dict[str, Any] | None = None,
        boost_reasoning: bool = False,
        usage: str = "chat",
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        """Call /api/olg/1/chat for lightweight assistant & text generation."""
        params: dict[str, Any] = {
            "prompt": prompt,
            "conversation_history": conversation_history or [],
            "boost_reasoning": bool(boost_reasoning),
            "usage": usage,
        }
        if system_prompt:
            params["system_prompt"] = system_prompt
        if schema is not None:
            params["schema"] = schema
        result = self._jsonrpc(
            "/api/olg/1/chat",
            params,
            operation="olg_chat",
            res_model=res_model,
            res_id=res_id,
        )
        content = result.get("content")
        if not isinstance(content, str):
            content = _extract_assistant_text(result.get("assistant") or result)
        return {
            "content": content,
            "assistant": result.get("assistant") or {},
            "raw": result,
        }

    @api.model
    def embed(
        self,
        texts: list[str],
        *,
        model: str | None = None,
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        """Request dense embedding vectors from /api/odoo_ai/1/get_embeddings."""
        if not texts:
            raise UserError(_("At least one input text is required for embeddings."))
        params: dict[str, Any] = {"input": list(texts)}
        if model:
            params["model"] = model
        return self._jsonrpc(
            "/api/odoo_ai/1/get_embeddings",
            params,
            operation="embed",
            res_model=res_model,
            res_id=res_id,
        )

    @api.model
    def ocr_parse(
        self,
        doc_type: str,
        documents_b64: list[str],
        *,
        webhook_url: str | None = None,
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        """Submit base64 documents to /api/extract/<doc_type>/2/parse."""
        if doc_type not in VALID_OCR_DOC_TYPES:
            raise UserError(_("Unsupported OCR document type: %s", doc_type))
        if not documents_b64:
            raise UserError(_("At least one document is required for OCR."))
        params: dict[str, Any] = {"documents": list(documents_b64)}
        if webhook_url:
            params["webhook_url"] = webhook_url
        return self._jsonrpc(
            f"/api/extract/{doc_type}/2/parse",
            params,
            operation="ocr_parse",
            res_model=res_model,
            res_id=res_id,
        )

    @api.model
    def ocr_get_result(
        self,
        doc_type: str,
        document_token: str,
        *,
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        """Poll OCR job status/result via /api/extract/<doc_type>/2/get_result."""
        if doc_type not in VALID_OCR_DOC_TYPES:
            raise UserError(_("Unsupported OCR document type: %s", doc_type))
        return self._jsonrpc(
            f"/api/extract/{doc_type}/2/get_result",
            {"document_token": document_token},
            operation="ocr_result",
            res_model=res_model,
            res_id=res_id,
        )

    @api.model
    def ocr_validate(self, doc_type: str, document_token: str) -> dict[str, Any]:
        """Acknowledge an OCR extraction via /api/extract/<doc_type>/2/validate."""
        if doc_type not in VALID_OCR_DOC_TYPES:
            raise UserError(_("Unsupported OCR document type: %s", doc_type))
        return self._jsonrpc(
            f"/api/extract/{doc_type}/2/validate",
            {"document_token": document_token},
            operation="ocr_validate",
        )

    @api.model
    def transcribe(
        self,
        audio_b64: str,
        *,
        mimetype: str = "audio/mpeg",
        language: str | None = None,
        res_model: str | None = None,
        res_id: int | None = None,
    ) -> dict[str, Any]:
        """Send base64 audio to /api/odoo_ai/1/get_transcription and return extracted text.

        Gateway contract (odoo-ai-gateway app/service.py transcribe):
        JSON-RPC params {"audio": <base64>, "mimetype": <audio MIME>, "language": <code>?}
        and result {"text": <transcript>}. The gateway forwards the audio to the
        configured OpenAI-compatible speech-to-text provider; Odoo never talks to the
        provider directly and never stores an API key.
        """
        audio = (audio_b64 or "").strip()
        if not audio:
            raise UserError(_("Audio data is required for transcription."))
        if audio.startswith("data:") and "," in audio:
            audio = audio.split(",", 1)[1]
        params: dict[str, Any] = {
            "audio": audio,
            "mimetype": (mimetype or "audio/mpeg").strip() or "audio/mpeg",
        }
        if language:
            params["language"] = language
        result = self._jsonrpc(
            "/api/odoo_ai/1/get_transcription",
            params,
            operation="transcribe",
            res_model=res_model,
            res_id=res_id,
        )
        text = result.get("text") if isinstance(result, dict) else ""
        return {
            "text": text.strip() if isinstance(text, str) else "",
            "raw": result,
        }


class CompleteAiLog(models.Model):
    _name = "complete.ai.log"
    _description = "AI Gateway Audit Log"
    _order = "id desc"

    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="User",
        default=lambda self: self.env.user,
    )
    operation = fields.Selection(
        selection=[
            ("health", "Health / Capabilities"),
            ("complete_sync", "Completion (Sync)"),
            ("complete_async", "Completion (Async)"),
            ("olg_chat", "OLG Chat"),
            ("embed", "Embeddings"),
            ("ocr_parse", "OCR Parse"),
            ("ocr_result", "OCR Result"),
            ("ocr_validate", "OCR Validate"),
            ("transcribe", "Transcription"),
            ("webhook", "Webhook Callback"),
        ],
        required=True,
        index=True,
    )
    endpoint_path = fields.Char(required=True)
    status = fields.Selection(
        selection=[("success", "Success"), ("error", "Error")],
        required=True,
        index=True,
    )
    duration_ms = fields.Integer(string="Duration (ms)")
    res_model = fields.Char(string="Record Model")
    res_id = fields.Integer(string="Record ID")
    summary = fields.Char()
    error_message = fields.Text()


class CompleteAiRequest(models.Model):
    _name = "complete.ai.request"
    _description = "Async AI Completion Request"
    _order = "id desc"

    _request_uuid_unique = models.Constraint(
        "unique(request_uuid)",
        "Async AI request UUID must be unique.",
    )

    request_uuid = fields.Char(required=True, index=True, readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Requested By",
        default=lambda self: self.env.user,
    )
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("done", "Completed"),
            ("error", "Error"),
        ],
        default="pending",
        required=True,
        index=True,
    )
    callback_model = fields.Char(readonly=True)
    callback_method = fields.Char(readonly=True)
    callback_res_id = fields.Integer(readonly=True)
    result_text = fields.Text(readonly=True)
    result_json = fields.Text(readonly=True)
    error_message = fields.Text(readonly=True)
    completed_at = fields.Datetime(readonly=True)

    @api.model
    def _handle_webhook_payload(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Validate HMAC signature and settle a pending async AI request."""
        request_uuid = payload.get("request_uuid")
        llm_result = payload.get("llm_result")
        llm_error = payload.get("llm_error")
        signature = payload.get("signature")
        if not isinstance(request_uuid, str) or not request_uuid:
            return 400, {"status": "missing_request_uuid"}

        gateway = self.env["complete.ai.gateway"]
        if not gateway._verify_webhook_signature(request_uuid, llm_result, llm_error, signature):
            gateway._log_call(
                operation="webhook",
                endpoint_path="/complete_ai/completion_result_ready",
                status="error",
                duration_ms=0,
                summary=request_uuid,
                error_message="Invalid webhook HMAC signature",
            )
            return 403, {"status": "invalid_signature"}

        ai_request = self.sudo().search([("request_uuid", "=", request_uuid)], limit=1)
        if not ai_request:
            return 404, {"status": "not_found"}

        now = fields.Datetime.now()
        if llm_error:
            ai_request.write(
                {
                    "state": "error",
                    "error_message": str(llm_error)[:2000],
                    "completed_at": now,
                }
            )
        else:
            ai_request.write(
                {
                    "state": "done",
                    "result_text": _extract_assistant_text(llm_result),
                    "result_json": json.dumps(llm_result, ensure_ascii=False),
                    "error_message": False,
                    "completed_at": now,
                }
            )

        gateway._log_call(
            operation="webhook",
            endpoint_path="/complete_ai/completion_result_ready",
            status="error" if llm_error else "success",
            duration_ms=0,
            res_model=ai_request.callback_model or None,
            res_id=ai_request.callback_res_id or None,
            summary=request_uuid,
            error_message=str(llm_error)[:500] if llm_error else "",
        )

        if (
            ai_request.callback_model
            and ai_request.callback_method
            and ai_request.callback_method.startswith(CALLBACK_METHOD_PREFIX)
            and ai_request.callback_model in self.env
        ):
            target = (
                self.env[ai_request.callback_model]
                .sudo()
                .browse(ai_request.callback_res_id)
                .exists()
            )
            if target and hasattr(target, ai_request.callback_method):
                getattr(target, ai_request.callback_method)(ai_request)

        return 200, {"status": "ok", "state": ai_request.state}
