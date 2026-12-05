# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only

import re

from markupsafe import Markup, escape
from odoo.addons.phone_validation.tools import phone_validation

OPT_OUT_KEYWORDS = frozenset({"stop", "unsubscribe", "stop promotions"})

SUPPORTED_ATTACHMENT_TYPES = {
    "image": ("image/jpeg", "image/png"),
    "video": ("video/mp4",),
    "audio": ("audio/aac", "audio/mp4", "audio/mpeg", "audio/amr", "audio/ogg"),
    "document": (
        "text/plain",
        "application/pdf",
        "application/vnd.ms-powerpoint",
        "application/msword",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
}

ALL_SUPPORTED_MIMES = frozenset(
    mime for group in SUPPORTED_ATTACHMENT_TYPES.values() for mime in group
)

RTL_LANG_PREFIXES = ("ar", "he", "fa", "ur")

_CODE_RE = re.compile(r"```([^`]+?)```")
_BOLD_RE = re.compile(r"(?<!\w)\*([^\*\n]+?)\*(?!\w)")
_ITALIC_RE = re.compile(r"(^|[\s(>])_([^_\n]+?)_(?=$|[\s.,!?;:)<])", re.MULTILINE)
_STRIKE_RE = re.compile(r"(?<!\w)~([^~\n]+?)~(?!\w)")
_URL_RE = re.compile(r"(https?://[^\s<]+)")


def format_whatsapp_text(raw_text):
    """Translate WhatsApp inline formatting into safe HTML without mangling URLs."""
    if not raw_text:
        return Markup("")
    escaped = str(escape(raw_text))
    # Preserve URLs before applying inline formatting (especially underscores in URLs)
    url_tokens = []

    def _stash_url(match):
        idx = len(url_tokens)
        url_tokens.append(match.group(1))
        return f"\x00WAURL{idx}\x00"

    protected = _URL_RE.sub(_stash_url, escaped)
    protected = _CODE_RE.sub(r"<code>\1</code>", protected)
    protected = _BOLD_RE.sub(r"<b>\1</b>", protected)
    protected = _ITALIC_RE.sub(r"\1<i>\2</i>", protected)
    protected = _STRIKE_RE.sub(r"<s>\1</s>", protected)

    for idx, url_val in enumerate(url_tokens):
        protected = protected.replace(
            f"\x00WAURL{idx}\x00",
            f'<a href="{url_val}" target="_blank" rel="noopener noreferrer">{url_val}</a>',
        )
    return Markup(protected.replace("\n", "<br/>"))


def normalize_opt_out_text(body_text):
    """Strip non-letter characters (preserving spaces) and lowercase for opt-out matching."""
    if not body_text:
        return ""
    cleaned = re.sub(r"[^a-zA-Z\s]", "", body_text)
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def format_wa_phone(number, country=None, force_format="WHATSAPP", raise_exception=False):
    """Format a phone string to WhatsApp digits-only or E.164."""
    if not number:
        return False
    raw = str(number).strip()
    if not raw:
        return False
    country_code = country.code if country else None
    country_phone_code = country.phone_code if country else None
    e164 = None
    try:
        candidate = phone_validation.phone_format(
            raw,
            country_code,
            country_phone_code,
            force_format="E164",
            raise_exception=True,
        )
        if candidate and re.fullmatch(r"\+\d{7,15}", candidate):
            e164 = candidate
    except Exception:
        e164 = None
    if not e164:
        digits = re.sub(r"\D", "", raw)
        if 7 <= len(digits) <= 15 and raw.startswith("+"):
            e164 = f"+{digits}"
        elif raise_exception:
            raise ValueError(f"Invalid phone number: {raw}")
        else:
            return False
    if force_format == "WHATSAPP":
        return e164.lstrip("+")
    return e164


def attachment_wa_category(mimetype):
    if not mimetype:
        return False
    base = mimetype.split(";")[0].strip().lower()
    for category, mimes in SUPPORTED_ATTACHMENT_TYPES.items():
        if base in mimes:
            return category
    return False
