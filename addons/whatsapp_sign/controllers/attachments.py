# Copyright 2026 Complete contributors
# SPDX-License-Identifier: AGPL-3.0-only
import hmac
import io
import os
import re
import zipfile
from urllib.parse import quote

from odoo import http
from odoo.addons.sign.models.sign_pdf_utils import as_raw_bytes
from odoo.http import request

_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def _build_content_disposition(filename: str) -> str:
    safe_ascii = (filename or "download").replace('"', "'").replace("\r", "").replace("\n", "")
    encoded = quote(safe_ascii, safe="")
    return f"attachment; filename=\"{safe_ascii}\"; filename*=UTF-8''{encoded}"


def _token_matches_request(sign_req, supplied_token: str) -> bool:
    if not sign_req or not supplied_token:
        return False
    candidate = str(supplied_token)
    if sign_req.access_token and hmac.compare_digest(sign_req.access_token, candidate):
        return True
    for signer_item in sign_req.request_item_ids:
        if signer_item.access_token and hmac.compare_digest(signer_item.access_token, candidate):
            return True
    return False


def _sanitize_archive_stem(raw_title: str | bool, fallback: str) -> str:
    cleaned = _UNSAFE_FILENAME_RE.sub("_", (raw_title or "").strip()).strip(" .")
    if cleaned:
        stem, _ext = os.path.splitext(cleaned)
        if stem.strip(" ."):
            return stem.strip(" .")
    fb = _UNSAFE_FILENAME_RE.sub("_", (fallback or "attachments").strip()).strip(" .")
    return fb or "attachments"


def _deduplicate_entry_name(raw_name: str, seen_lower: set[str]) -> str:
    base_name = os.path.basename((raw_name or "attachment").strip()) or "attachment"
    if base_name.lower() not in seen_lower:
        seen_lower.add(base_name.lower())
        return base_name
    stem, ext = os.path.splitext(base_name)
    counter = 1
    while True:
        candidate = f"{stem} ({counter}){ext}"
        if candidate.lower() not in seen_lower:
            seen_lower.add(candidate.lower())
            return candidate
        counter += 1


class WhatsAppSignAttachmentController(http.Controller):
    @http.route(
        [
            "/sign/download/attachments/<int:request_id>/<string:token>",
            "/sign/download/attachments/<int:request_id>/<string:token>/<int:attachment_id>",
        ],
        type="http",
        auth="public",
        methods=["GET"],
        sitemap=False,
    )
    def download_request_attachments(self, request_id, token, attachment_id=None, **kwargs):
        sign_req = request.env["sign.request"].sudo().browse(request_id).exists()
        if not _token_matches_request(sign_req, token):
            raise request.not_found()

        attachments = sign_req.attachment_ids.sudo()
        if attachment_id is not None:
            attachments = attachments.filtered(lambda att, aid=attachment_id: att.id == aid)
        if not attachments:
            raise request.not_found()

        if len(attachments) == 1:
            att = attachments[0]
            payload = as_raw_bytes(att.raw)
            headers = [
                ("Content-Type", att.mimetype or "application/octet-stream"),
                ("Content-Length", str(len(payload))),
                ("Content-Disposition", _build_content_disposition(att.name or "attachment")),
                ("X-Content-Type-Options", "nosniff"),
            ]
            return request.make_response(payload, headers=headers)

        buf = io.BytesIO()
        seen_names: set[str] = set()
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
            for att in attachments.sorted("id"):
                entry_name = _deduplicate_entry_name(att.name or f"file_{att.id}", seen_names)
                archive.writestr(entry_name, as_raw_bytes(att.raw))
        zip_bytes = buf.getvalue()
        archive_stem = _sanitize_archive_stem(
            sign_req.subject, sign_req.reference or f"request_{sign_req.id}"
        )
        headers = [
            ("Content-Type", "application/zip"),
            ("Content-Length", str(len(zip_bytes))),
            ("Content-Disposition", _build_content_disposition(f"{archive_stem}.zip")),
            ("X-Content-Type-Options", "nosniff"),
        ]
        return request.make_response(zip_bytes, headers=headers)
