# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
"""Generate SEO meta title/description/keywords with the Complete AI Gateway."""

from __future__ import annotations

import html as html_lib
import json

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext

SEO_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "title": {
            "type": "string",
            "description": "Meta title. Concise and descriptive, at most 65 characters.",
        },
        "description": {
            "type": "string",
            "description": "Meta description, 50 to 160 characters, summarizing the page.",
        },
        "keywords": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Up to 7 relevant keywords or short phrases.",
        },
    },
    "required": ["title", "description", "keywords"],
}

MAX_CONTENT_CHARS = 6000
MAX_TITLE_CHARS = 70
MAX_KEYWORDS = 7


def _clean_text(value: str, limit: int = MAX_CONTENT_CHARS) -> str:
    text = " ".join(html_lib.unescape(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _decode_json(text: str) -> dict:
    """Parse model output, tolerating markdown fences and a leading preamble."""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("```", 2)[1] if raw.count("```") >= 2 else raw
        if raw.lstrip().lower().startswith("json"):
            raw = raw.lstrip()[4:]
    raw = raw.strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end <= start:
            raise UserError(
                "The AI Gateway returned SEO output that is not valid JSON."
            ) from None
        try:
            parsed = json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            raise UserError(
                "The AI Gateway returned SEO output that is not valid JSON."
            ) from None
    return parsed if isinstance(parsed, dict) else {}


def _normalize_keywords(value) -> list[str]:
    if isinstance(value, str):
        items = value.replace(";", ",").split(",")
    elif isinstance(value, (list, tuple)):
        items = value
    else:
        return []
    seen: list[str] = []
    for item in items:
        keyword = " ".join(str(item).split()).strip(" ,;")
        if not keyword or len(keyword) > 60:
            continue
        lowered = keyword.casefold()
        if lowered not in {k.casefold() for k in seen}:
            seen.append(keyword)
        if len(seen) >= MAX_KEYWORDS:
            break
    return seen


def _normalize_title(value: str, fallback: str) -> str:
    title = " ".join((value or "").split()).strip(" -|,;")
    if not title:
        return fallback[:MAX_TITLE_CHARS]
    return title[:MAX_TITLE_CHARS].rstrip()


def _normalize_description(value: str) -> str:
    description = " ".join((value or "").split())
    if len(description) > 160:
        description = description[:159].rstrip() + "…"
    return description


class CompleteAiWebsiteSeo(models.AbstractModel):
    _name = "complete.ai.website.seo"
    _description = "Website SEO AI Helper"

    @api.model
    def _seo_fields_present(self, record) -> bool:
        return (
            "website_meta_title" in record._fields
            and "website_meta_description" in record._fields
        )

    @api.model
    def _check_seo_access(self, record) -> None:
        """Allow website editors, or any user who can write the record."""
        user = self.env.user
        if user.has_group("website.group_website_restricted_editor"):
            return
        try:
            record.check_access("write")
        except AccessError as exc:
            raise UserError(
                _("You do not have permission to generate SEO metadata for this page.")
            ) from exc

    @api.model
    def _collect_page_content(self, record) -> str:
        """Collect visible-ish page text: arch, description/body fields, record name."""
        parts: list[str] = []
        name = getattr(record, "display_name", "") or ""
        if name:
            parts.append(name)
        for field_name in ("website_meta_title", "subtitle", "description", "description_short"):
            if field_name in record._fields and record[field_name]:
                value = record[field_name]
                if isinstance(value, str):
                    parts.append(html2plaintext(value) if "<" in value else value)
        arch = ""
        for arch_source in ("view_id.arch", "arch"):
            try:
                arch = record.mapped(arch_source) if "." in arch_source else record[arch_source]
            except (AttributeError, KeyError):
                arch = None
            if arch:
                if isinstance(arch, list):
                    arch = "\n".join(item for item in arch if item)
                break
        if arch:
            parts.append(html2plaintext(arch))
        content = "\n".join(part for part in parts if part and part.strip())
        return _clean_text(content)

    @api.model
    def _language_code(self, record, lang: str | None = None) -> str:
        if lang:
            return str(lang).replace("_", "-").split("-")[0]
        code = self.env.context.get("lang") or self.env.lang or "en_US"
        return str(code).replace("_", "-").split("-")[0]

    @api.model
    def generate_seo(self, res_model: str, res_id: int, *, lang: str | None = None) -> dict:
        """Ask the gateway for meta title/description/keywords from page content."""
        if res_model not in self.env:
            raise UserError(_("Unknown model for SEO generation: %s", res_model))
        record = self.env[res_model].browse(int(res_id)).exists()
        if not record:
            raise UserError(_("The page to optimize no longer exists."))
        if not self._seo_fields_present(record):
            raise UserError(
                _("The model %s does not support website SEO meta fields.", res_model)
            )
        self._check_seo_access(record)
        content = self._collect_page_content(record)
        if not content.strip():
            raise UserError(
                _("This page has no readable content to build SEO metadata from.")
            )
        language_code = self._language_code(record, lang)
        current_title = record.website_meta_title or record.display_name or ""
        current_description = record.website_meta_description or ""
        current_keywords = record.website_meta_keywords or ""
        lang_record = self.env["res.lang"]._lang_get(self.env.lang or "en_US")
        language_name = lang_record.name or language_code
        instructions = (
            "You write search-engine metadata for an Odoo website page. "
            f"Reply in {language_name} ({language_code}). Return ONLY a JSON object "
            "matching the schema: title (<= 65 chars, no site name suffix), "
            "description (50-160 chars, natural, no clickbait), keywords (up to 7 "
            "short phrases). Base everything on the page content."
        )
        user_prompt = (
            f"Page content:\n{content}\n\n"
            f"Current meta title: {current_title or '(empty)'}\n"
            f"Current meta description: {current_description or '(empty)'}\n"
            f"Current meta keywords: {current_keywords or '(empty)'}"
        )
        result = self.env["complete.ai.gateway"].complete_sync(
            [{"role": "user", "content": user_prompt}],
            instructions=[instructions],
            schema=SEO_SCHEMA,
            usage="seo",
            res_model=res_model,
            res_id=record.id,
        )
        data = _decode_json(result.get("text") or "")
        title = _normalize_title(
            str(data.get("title") or ""), current_title or record.display_name or ""
        )
        description = _normalize_description(str(data.get("description") or ""))
        keywords = _normalize_keywords(data.get("keywords"))
        if not title and not description and not keywords:
            raise UserError(_("The AI Gateway returned no usable SEO metadata."))
        return {
            "title": title,
            "description": description,
            "keywords": keywords,
            "language": language_code,
            "content_chars": len(content),
        }

    @api.model
    def apply_seo(self, res_model: str, res_id: int, values: dict) -> dict:
        """Write generated SEO values on the record (used by the dialog/buttons)."""
        record = self.env[res_model].browse(int(res_id)).exists()
        if not record:
            raise UserError(_("The page to optimize no longer exists."))
        self._seo_fields_present(record)
        self._check_seo_access(record)
        allowed = {}
        if values.get("title") and "website_meta_title" in record._fields:
            allowed["website_meta_title"] = _normalize_title(values["title"], "")
        if values.get("description") and "website_meta_description" in record._fields:
            allowed["website_meta_description"] = _normalize_description(values["description"])
        if values.get("keywords") and "website_meta_keywords" in record._fields:
            keywords = _normalize_keywords(values["keywords"])
            if keywords:
                allowed["website_meta_keywords"] = ",".join(keywords)
        if not allowed:
            raise UserError(_("No SEO values to apply."))
        record.write(allowed)
        return allowed
