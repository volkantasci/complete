# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Text extraction and JSON parsing utilities for Complete Productivity AI."""

from __future__ import annotations

import base64
import io
import json
import re
from typing import Any

from odoo.tools import html2plaintext


def decode_binary_bytes(binary_value) -> bytes:
    """Convert an Odoo Binary field value into raw bytes."""
    if not binary_value:
        return b""
    if hasattr(binary_value, "content"):
        return binary_value.content or b""
    if isinstance(binary_value, bytes):
        try:
            return base64.b64decode(binary_value, validate=True)
        except Exception:
            return binary_value
    if isinstance(binary_value, str):
        try:
            return base64.b64decode(binary_value.encode("ascii"))
        except Exception:
            return binary_value.encode("utf-8", errors="ignore")
    return bytes(binary_value)


def extract_document_text(
    binary_value,
    filename: str = "",
    mimetype: str = "",
    max_chars: int = 12000,
) -> str:
    """Extract readable plain text from text, HTML, CSV/JSON/XML, or PDF payloads."""
    raw = decode_binary_bytes(binary_value)
    if not raw:
        return ""
    lower_name = (filename or "").lower()
    lower_mime = (mimetype or "").lower()

    if lower_name.endswith(".pdf") or "pdf" in lower_mime or raw.startswith(b"%PDF"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(raw))
            chunks = [page.extract_text() or "" for page in reader.pages[:20]]
            pdf_text = "\n".join(c.strip() for c in chunks if c.strip())
            if pdf_text:
                return pdf_text[:max_chars]
        except Exception:
            pass
        # Fallback for minimal/plain-text PDF streams
        decoded = raw.decode("latin-1", errors="ignore")
        cleaned = re.sub(r"[^\x20-\x7e\n\r\t]+", " ", decoded)
        return re.sub(r"\s+", " ", cleaned).strip()[:max_chars]

    text = raw.decode("utf-8", errors="replace")
    if lower_name.endswith((".html", ".htm")) or "html" in lower_mime:
        text = html2plaintext(text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:max_chars]


def parse_json_payload(content: str, fallback_key: str) -> dict[str, Any]:
    """Parse structured JSON returned by an LLM, gracefully tolerating markdown fences."""
    text = (content or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {fallback_key: text}
    return parsed if isinstance(parsed, dict) else {fallback_key: text}
