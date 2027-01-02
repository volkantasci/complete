# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Helpers for AI field generation: value parsing, type coercion, prompt tokens.

This module is the single place that knows how a text (or JSON) answer from
the AI gateway is turned into a stored Odoo field value. Everything that may
reject an answer does so with a plain ValueError so the configuration model
can translate it into a logged, user-facing error.
"""

from __future__ import annotations

import json
import re
from typing import Any

# The first prompt template shipped with the module. Kept in Python so the
# data file and the runtime default cannot drift apart.
DEFAULT_PROMPT_TEMPLATE = (
    "You are filling the field '{field_label}' ({field_name}) of the record "
    "{model_name} named '{record_name}'.\n"
    "Instructions: {instructions}\n"
)

DEFAULT_SYSTEM_PROMPT = (
    "You are an ERP data assistant. Fill the requested field from the record "
    "context. Answer with the field value only, without explanations or "
    "markdown formatting. If the context does not contain enough information, "
    "answer with an empty string."
)

# Field types that an AI field may target. Types such as binary, one2many,
# many2many or reference cannot be represented unambiguously as text and are
# rejected at configuration time.
TARGET_TTYPES = frozenset(
    {
        "char",
        "text",
        "html",
        "integer",
        "float",
        "monetary",
        "date",
        "datetime",
        "boolean",
        "selection",
        "many2one",
    }
)

_WS_RE = re.compile(r"\s+")
_FENCE_RE = re.compile(r"^\s*```(?:[a-zA-Z0-9_-]+)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL)
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?$"
)


def strip_code_fence(text: str) -> str:
    """Remove a single surrounding markdown code fence, if the answer has one."""
    value = (text or "").strip()
    match = _FENCE_RE.match(value)
    if match:
        return match.group(1).strip()
    return value


def render_field_context(record, field_names: list[str], max_chars: int = 6000) -> str:
    """Render readable context for *record* restricted to *field_names*.

    The context deliberately lists only the fields the configuration allows
    the AI to read, in the order given, and truncates long values. Relations
    are rendered by display name so that the prompt reads naturally.
    """
    if not field_names:
        return ""
    lines: list[str] = []
    remaining = max_chars
    for name in field_names:
        if name not in record._fields:
            continue
        field = record._fields[name]
        if field.type in {"binary", "one2many", "many2many", "reference", "properties"}:
            continue
        value = record[name]
        if field.type == "many2one":
            rendered = value.display_name if value else ""
        elif field.type == "boolean":
            rendered = "yes" if value else "no"
        elif field.type == "selection" and value is not False:
            rendered = _selection_label(record, field, value)
        elif value is False and field.type not in {"char", "text", "html"}:
            rendered = ""
        else:
            rendered = "" if value is None else str(value)
        rendered = _WS_RE.sub(" ", rendered).strip()
        if not rendered:
            continue
        line = f"{field.string} ({name}): {rendered}"
        if len(line) > remaining:
            line = line[: max(0, remaining - 15)] + " ... (truncated)"
        if line:
            lines.append(line)
            remaining -= len(line) + 1
        if remaining <= 0:
            break
    return "\n".join(lines)


def _selection_label(record, field, value) -> str:
    selection = (
        field._description_selection(record.env)
        if hasattr(field, "_description_selection")
        else field.selection
    )
    for key, label in selection or []:
        if key == value:
            return str(label)
    return str(value)


def render_template(template: str, values: dict[str, Any]) -> str:
    """Replace *{name}* tokens; unknown tokens are left untouched instead of raising."""
    rendered = template or ""
    for key, val in values.items():
        rendered = rendered.replace("{" + key + "}", "" if val is None else str(val))
    return rendered


def build_messages(
    *,
    system_prompt: str,
    prompt_text: str,
    context_text: str,
) -> list[dict[str, str]]:
    """Build the gateway chat messages: context first, then the instruction."""
    sections = []
    if (context_text or "").strip():
        sections.append("Record context:\n" + context_text.strip())
    if (prompt_text or "").strip():
        sections.append((prompt_text or "").strip())
    user_content = "\n\n".join(sections) or "Fill the requested field."
    return [
        {"role": "system", "content": (system_prompt or DEFAULT_SYSTEM_PROMPT).strip()},
        {"role": "user", "content": user_content},
    ]


def parse_value(record, field_name: str, raw_text: Any) -> Any:
    """Coerce the AI answer into a value accepted by *field_name* of *record*.

    Raises ValueError with a human-readable reason when the answer cannot be
    represented in the target field. The caller never stores a partial value.
    """
    field = record._fields[field_name]
    ttype = field.type
    text = strip_code_fence(raw_text if isinstance(raw_text, str) else str(raw_text or ""))

    if ttype == "char":
        value = text.splitlines()[0].strip() if text else ""
        value = value[: int(field.size or 0) or 1024]
        return value or False
    if ttype in {"text", "html"}:
        return text or False
    if ttype == "boolean":
        return _parse_boolean(text)
    if ttype == "integer":
        return _parse_integer(text)
    if ttype in {"float", "monetary"}:
        return _parse_float(text)
    if ttype == "date":
        return _parse_date(text)
    if ttype == "datetime":
        return _parse_datetime(text)
    if ttype == "selection":
        return _parse_selection(field, text)
    if ttype == "many2one":
        return _parse_many2one(record.env, field, text)
    raise ValueError(f"Unsupported target field type: {ttype}")


def _parse_boolean(text: str) -> bool:
    normalized = text.strip().lower()
    if normalized in {"true", "yes", "1", "y", "on", "evet", "checked"}:
        return True
    if normalized in {"false", "no", "0", "n", "off", "hayir", "hayır", "unchecked", ""}:
        return False
    raise ValueError(f"Expected a yes/no answer, got: {text[:60]!r}")


def _first_number_token(text: str, integer: bool) -> str:
    pattern = r"-?\d[\d\s.,]*" if not integer else r"-?\d[\d\s.,]*"
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"Expected a number, got: {text[:60]!r}")
    token = match.group(0).strip().rstrip(".,")
    return token


def _parse_integer(text: str) -> int:
    if not text.strip():
        raise ValueError("Expected an integer, got an empty answer.")
    token = _first_number_token(text, integer=True)
    cleaned = token.replace(" ", "").replace(".", "").replace(",", "")
    try:
        return int(cleaned)
    except ValueError as exc:
        raise ValueError(f"Expected an integer, got: {text[:60]!r}") from exc


def _parse_float(text: str) -> float:
    if not text.strip():
        raise ValueError("Expected a number, got an empty answer.")
    token = _first_number_token(text, integer=False)
    normalized = token.replace(" ", "")
    if "," in normalized and "." in normalized:
        # Whichever separator comes last is the decimal separator.
        if normalized.rfind(",") > normalized.rfind("."):
            normalized = normalized.replace(".", "").replace(",", ".")
        else:
            normalized = normalized.replace(",", "")
    elif "," in normalized:
        head, _sep, tail = normalized.rpartition(",")
        normalized = head.replace(",", "") + ("." + tail if 0 < len(tail) <= 2 else "")
        if len(tail) > 2:
            normalized = head.replace(",", "") + tail
    try:
        return float(normalized)
    except ValueError as exc:
        raise ValueError(f"Expected a number, got: {text[:60]!r}") from exc


def _parse_date(text: str) -> str:
    value = text.strip().strip('"').strip("'").strip()
    match = re.search(r"(\d{4})\s?[-/.]\s?(\d{1,2})\s?[-/.]\s?(\d{1,2})", value)
    if not match:
        raise ValueError(f"Expected a YYYY-MM-DD date, got: {text[:60]!r}")
    return f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"


def _parse_datetime(text: str) -> str:
    value = text.strip().strip('"').strip("'").strip()
    if not _DATETIME_RE.match(value):
        raise ValueError(f"Expected a YYYY-MM-DD HH:MM:SS datetime, got: {text[:60]!r}")
    value = value.replace("T", " ")
    value = re.sub(r"(?:Z|[+-]\d{2}:?\d{2})$", "", value).strip()
    if len(value) == 16:
        value += ":00"
    return value


def _parse_selection(field, text: str) -> str:
    normalized = text.strip().lower()
    selection = list(field.selection or [])
    for key, label in selection:
        if normalized in {str(key).lower(), str(label).lower()}:
            return key
    options = ", ".join(f"{key} ({label})" for key, label in selection)
    raise ValueError(f"Answer {text[:60]!r} is not one of: {options}")


def _parse_many2one(env, field, text: str):
    model_name = field.comodel_name
    if model_name not in env:
        raise ValueError(f"Target relation {model_name} is not available.")
    Model = env[model_name]
    value = text.strip().strip('"').strip("'").strip()
    if value.startswith("{") and value.endswith("}"):
        try:
            payload = json.loads(value)
        except ValueError:
            payload = {}
        if isinstance(payload, dict):
            for key in ("id", "res_id", "record_id"):
                if key in payload:
                    return _validate_record_id(Model, payload[key])
            for key in ("name", "display_name"):
                if payload.get(key):
                    value = str(payload[key])
                    break
            else:
                value = ""
    renamed = Model._rec_name if hasattr(Model, "_rec_name") else None
    if value.isdigit():
        return _validate_record_id(Model, value)
    if renamed and renamed in Model._fields:
        records = Model.search([(renamed, "=ilike", value)], limit=2)
        if len(records) == 1:
            return records.id
        if len(records) > 1:
            raise ValueError(f"Answer {value!r} matches more than one {model_name} record.")
    raise ValueError(f"No {model_name} record found for answer {text[:60]!r}")


def _validate_record_id(Model, raw_id: Any) -> int:
    try:
        record_id = int(raw_id)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid record id: {raw_id!r}") from exc
    if not Model.browse(record_id).exists():
        raise ValueError(f"{Model._name} record {record_id} does not exist.")
    return record_id
